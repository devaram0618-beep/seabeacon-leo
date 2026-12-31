import { useEffect, useMemo, useState } from "react";
import { DopplerChart } from "./components/DopplerChart";
import { SarMap } from "./components/SarMap";
import type {
  EpochRow,
  FixRow,
  ForecastResponse,
  MetricsResponse,
  PacketRow,
  StateResponse,
  TrackRow,
} from "./types";

const LEADS = [1, 3, 6, 12, 24];

export function App() {
  const [tab, setTab] = useState<"map" | "honesty">("map");
  const [leadH, setLeadH] = useState<number>(12);
  const [showCandidates, setShowCandidates] = useState<boolean>(false);
  const [state, setState] = useState<StateResponse | null>(null);
  const [epochs, setEpochs] = useState<EpochRow[]>([]);
  const [packets, setPackets] = useState<PacketRow[]>([]);
  const [fixes, setFixes] = useState<FixRow[]>([]);
  const [track, setTrack] = useState<TrackRow[]>([]);
  const [forecast, setForecast] = useState<ForecastResponse["forecast"] | null>(null);
  const [metrics, setMetrics] = useState<MetricsResponse["metrics"] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async (selectedLead: number) => {
    try {
      const [stR, epR, pkR, fxR, trR, fcR] = await Promise.all([
        fetch("/api/v1/state"),
        fetch("/api/v1/epochs"),
        fetch("/api/v1/packets?limit=40"),
        fetch("/api/v1/fixes"),
        fetch("/api/v1/track"),
        fetch(`/api/v1/forecast?lead_h=${selectedLead}`),
      ]);
      if (stR.ok) setState(await stR.json());
      if (epR.ok) setEpochs((await epR.json()).epochs ?? []);
      if (pkR.ok) setPackets((await pkR.json()).packets ?? []);
      if (fxR.ok) setFixes((await fxR.json()).fixes ?? []);
      if (trR.ok) setTrack((await trR.json()).track ?? []);
      if (fcR.ok) setForecast((await fcR.json()).forecast ?? null);
      const mR = await fetch("/api/v1/metrics");
      if (mR.ok) setMetrics((await mR.json()).metrics ?? null);
      setError(null);
    } catch (e) {
      setError(String(e));
    }
  };

  useEffect(() => {
    loadAll(leadH);
    const id = window.setInterval(() => loadAll(leadH), 4000);
    return () => window.clearInterval(id);
  }, [leadH]);

  const dopplerFix = useMemo(() => [...fixes].reverse().find((f) => f.source === "doppler") ?? null, [fixes]);
  const gnssFix = useMemo(() => [...fixes].reverse().find((f) => f.source === "gnss") ?? null, [fixes]);
  const modeLabel = (state?.mode ?? "virtual").toUpperCase();
  const lastPkt = packets.length > 0 ? packets[packets.length - 1] : null;
  const okCount = packets.filter((p) => p.ok).length;
  const perPct = packets.length > 0 ? ((packets.length - okCount) / packets.length) * 100 : 0;

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-dot" />
          <strong>SeaBeacon-LEO</strong>
          <span className="subtitle">PS-03 Maritime SAR Operations</span>
        </div>
        <div className="badges">
          <span className={`badge mode-${(state?.mode ?? "virtual").toLowerCase()}`}>MODE: {modeLabel}</span>
          <span className="badge source">ORBIT: EMULATED</span>
          <span className="badge source">ENV: {state?.env_source ?? "SYNTHETIC"}</span>
          {state?.stale && <span className="badge stale">STALE &gt; 15s</span>}
          <button className={`tab-btn ${tab === "map" ? "active" : ""}`} onClick={() => setTab("map")}>
            Operations Map
          </button>
          <button className={`tab-btn ${tab === "honesty" ? "active" : ""}`} onClick={() => setTab("honesty")}>
            Honesty &amp; Spec
          </button>
        </div>
      </header>

      {error && <div className="banner-err">API unreachable: {error}</div>}

      {tab === "map" ? (
        <main className="grid-main">
          <section className="map-pane">
            <SarMap
              dopplerFix={dopplerFix}
              gnssFix={gnssFix}
              track={track}
              forecast={forecast}
              showCandidates={showCandidates}
            />
            <div className="map-controls">
              <label>
                Forecast Lead: <strong>{leadH} h</strong>
                <input
                  type="range"
                  min={0}
                  max={LEADS.length - 1}
                  value={Math.max(0, LEADS.indexOf(leadH))}
                  onChange={(e) => setLeadH(LEADS[Number(e.target.value)])}
                />
              </label>
              <label className="chk">
                <input
                  type="checkbox"
                  checked={showCandidates}
                  onChange={(e) => setShowCandidates(e.target.checked)}
                />
                Show A/B Mirror Candidates (no-prior)
              </label>
              {forecast && <span className="area-chip">95% Area: {forecast.area_km2.toFixed(2)} km²</span>}
            </div>
          </section>

          <aside className="side-pane">
            <div className="card">
              <h3>Position Fixes (Blind vs GNSS/SIM)</h3>
              <div className="kv-grid">
                <div>
                  <span className="k">Blind Doppler</span>
                  <span className="v">
                    {dopplerFix ? `${dopplerFix.lat.toFixed(4)}°, ${dopplerFix.lon.toFixed(4)}°` : "Insufficient"}
                  </span>
                </div>
                <div>
                  <span className="k">σ along / cross</span>
                  <span className="v">
                    {dopplerFix
                      ? `${Math.round(dopplerFix.sig_along_m)} m / ${Math.round(dopplerFix.sig_cross_m)} m`
                      : "—"}
                  </span>
                </div>
                <div>
                  <span className="k">GNSS / SIM Fix</span>
                  <span className="v">
                    {gnssFix ? `${gnssFix.lat.toFixed(4)}°, ${gnssFix.lon.toFixed(4)}°` : "GNSS DENIED"}
                  </span>
                </div>
                <div>
                  <span className="k">Eval Error [{metrics?.label ?? modeLabel}]</span>
                  <span className="v">
                    {metrics?.doppler_rms_m != null ? `${(metrics.doppler_rms_m / 1000).toFixed(2)} km` : "Run active"}
                  </span>
                </div>
              </div>
            </div>

            <div className="card">
              <h3>Doppler Curve &amp; Residuals ({epochs.length} epochs)</h3>
              <DopplerChart epochs={epochs} dopplerFix={dopplerFix} />
            </div>

            <div className="card">
              <h3>RF Link Panel (433.92 MHz LoRa)</h3>
              <div className="kv-grid">
                <div>
                  <span className="k">Last RSSI</span>
                  <span className="v">{lastPkt ? `${lastPkt.rssi.toFixed(1)} dBm` : "—"}</span>
                </div>
                <div>
                  <span className="k">Last SNR</span>
                  <span className="v">{lastPkt ? `${lastPkt.snr.toFixed(2)} dB` : "—"}</span>
                </div>
                <div>
                  <span className="k">Window PER</span>
                  <span className="v">{perPct.toFixed(2)}% ({packets.length} pkts)</span>
                </div>
                <div>
                  <span className="k">Last FEI</span>
                  <span className="v">{lastPkt ? `${lastPkt.fei_hz.toFixed(1)} Hz` : "—"}</span>
                </div>
              </div>
            </div>

            <div className="card">
              <h3>Alerts &amp; Rescue State</h3>
              <ul className="alert-list">
                {(state?.alerts ?? []).length === 0 && <li className="muted">No alerts emitted.</li>}
                {(state?.alerts ?? []).map((a, i) => (
                  <li key={i} className={`alert-item lvl-${a.level.toLowerCase()}`}>
                    <span className="lvl">{a.level}</span>
                    <span>{a.message}</span>
                    <span className="ack">{a.ack_state}</span>
                  </li>
                ))}
              </ul>
            </div>
          </aside>
        </main>
      ) : (
        <main className="honesty-page">
          <div className="card">
            <h2>Honesty &amp; Scope Declaration</h2>
            <p>
              Every number on the Operations Map comes live from the SeaBeacon-LEO API (<code>/api/v1/*</code>) for run{" "}
              <code>{state?.run_id ?? "none"}</code>. Current mode: <strong>{modeLabel}</strong>.
            </p>
            <table className="honesty-table">
              <thead>
                <tr>
                  <th>Component</th>
                  <th>Status in This Mode</th>
                  <th>Notes</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Radio link, crystals, FEI, CRC</td>
                  <td><span className="badge mode-hil">{state?.honesty.radio_link ?? modeLabel}</span></td>
                  <td>Real SX1278 LoRa hardware in REAL/HIL; software model in VIRTUAL/REPLAY.</td>
                </tr>
                <tr>
                  <td>LEO satellite &amp; orbit Doppler</td>
                  <td><span className="badge source">EMULATED</span></td>
                  <td>Carrier stepped via RegFrf (61.035 Hz step) with K=4 packet trains; constant TX power.</td>
                </tr>
                <tr>
                  <td>Ocean wind &amp; currents</td>
                  <td><span className="badge source">{state?.env_source ?? "SYNTHETIC"}</span></td>
                  <td>Open-Meteo (CC BY 4.0) with cache &amp; smooth synthetic fallback.</td>
                </tr>
                <tr>
                  <td>Leeway object coefficients</td>
                  <td><span className="badge source">PUBLISHED</span></td>
                  <td>Loaded directly from OpenDrift OBJECTPROP.DAT (USCG Allen &amp; Plourde 1999 / Allen 2005).</td>
                </tr>
                <tr>
                  <td>Link-budget fading / ML / 406 MHz</td>
                  <td><span className="badge stale">NOT USED</span></td>
                  <td>No machine learning, no cloud requirement, no 406 MHz transmission.</td>
                </tr>
                <tr>
                  <td>Regulatory conformance</td>
                  <td><span className="badge stale">TO BE VERIFIED</span></td>
                  <td>Indoor bench-scale, 433.92 MHz, ≤10 mW ERP, ≤10% duty cycle (G.S.R. 347(E), 2022).</td>
                </tr>
              </tbody>
            </table>
          </div>
          {metrics && (
            <div className="card">
              <h3>Post-Run Evaluator Metrics [{metrics.label}]</h3>
              <div className="kv-grid">
                <div><span className="k">Orbit</span><span className="v">{metrics.orbit_name} ({metrics.orbit_source})</span></div>
                <div><span className="k">Max Elevation</span><span className="v">{metrics.max_elev_deg?.toFixed(2)}°</span></div>
                <div><span className="k">Duty Cycle</span><span className="v">{metrics.duty_cycle_pct?.toFixed(2)}%</span></div>
                <div><span className="k">Doppler RMS</span><span className="v">{metrics.doppler_rms_m != null ? `${(metrics.doppler_rms_m / 1000).toFixed(3)} km` : "—"}</span></div>
                <div><span className="k">NEES (raw mean)</span><span className="v">{metrics.nees_raw_mean?.toFixed(3) ?? "—"}</span></div>
                <div><span className="k">Total PER</span><span className="v">{(metrics.per_total * 100).toFixed(2)}%</span></div>
              </div>
              <p className="muted" style={{ marginTop: 10 }}>{metrics.honesty_note}</p>
            </div>
          )}
        </main>
      )}
    </div>
  );
}
