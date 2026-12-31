import type { EpochRow, FixRow } from "../types";

interface Props {
  epochs: EpochRow[];
  dopplerFix: FixRow | null;
}

export function DopplerChart({ epochs, dopplerFix }: Props) {
  if (epochs.length === 0) {
    return <div className="empty-panel">No epoch observations yet.</div>;
  }

  const t0 = epochs[0].t_orbit;
  const xs = epochs.map((e) => e.t_orbit - t0);
  const ys = epochs.map((e) => e.f_hz);
  const fitCurve = dopplerFix?.quality?.fit_curve as { t_orbit: number[]; f_hz: number[] } | undefined;
  const residuals = (dopplerFix?.quality?.residuals_hz as number[] | undefined) ?? [];

  const allY = [...ys, ...(fitCurve?.f_hz ?? [])];
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs, minX + 1);
  const minY = Math.min(...allY);
  const maxY = Math.max(...allY, minY + 1);
  const padY = (maxY - minY) * 0.08;

  const w = 420;
  const h1 = 150;
  const h2 = 75;
  const pl = 44;
  const pr = 10;
  const sx = (x: number) => pl + ((x - minX) / (maxX - minX)) * (w - pl - pr);
  const sy = (y: number) => 12 + (1 - (y - (minY - padY)) / (maxY - minY + 2 * padY)) * (h1 - 26);

  const curvePath = fitCurve
    ? fitCurve.t_orbit
        .map((t, i) => `${i === 0 ? "M" : "L"}${sx(t - t0).toFixed(1)},${sy(fitCurve.f_hz[i]).toFixed(1)}`)
        .join(" ")
    : "";

  const maxRes = Math.max(20, ...residuals.map((r) => Math.abs(r)));
  const sr = (r: number) => h2 / 2 - (r / maxRes) * (h2 / 2 - 8);

  return (
    <div className="doppler-charts">
      <svg viewBox={`0 0 ${w} ${h1}`} className="svg-chart">
        <line x1={pl} y1={12} x2={pl} y2={h1 - 14} stroke="#334155" />
        <line x1={pl} y1={h1 - 14} x2={w - pr} y2={h1 - 14} stroke="#334155" />
        <text x={4} y={20} fill="#94a3b8" fontSize="9">{(maxY / 1000).toFixed(1)} kHz</text>
        <text x={4} y={h1 - 16} fill="#94a3b8" fontSize="9">{(minY / 1000).toFixed(1)} kHz</text>
        {curvePath && <path d={curvePath} fill="none" stroke="#f43f5e" strokeWidth="1.6" />}
        {epochs.map((e, i) => (
          <circle key={e.epoch_key} cx={sx(xs[i])} cy={sy(e.f_hz)} r={2.3} fill="#38bdf8" />
        ))}
      </svg>
      <div className="chart-caption">Residuals (Hz) — blind LM fit</div>
      <svg viewBox={`0 0 ${w} ${h2}`} className="svg-chart">
        <line x1={pl} y1={h2 / 2} x2={w - pr} y2={h2 / 2} stroke="#475569" strokeDasharray="3 3" />
        <text x={4} y={14} fill="#94a3b8" fontSize="9">+{maxRes.toFixed(0)}</text>
        <text x={4} y={h2 - 6} fill="#94a3b8" fontSize="9">-{maxRes.toFixed(0)}</text>
        {residuals.slice(0, epochs.length).map((r, i) => {
          const x = sx(xs[i]);
          const y = sr(r);
          const mid = h2 / 2;
          return (
            <line
              key={i}
              x1={x}
              x2={x}
              y1={mid}
              y2={y}
              stroke={Math.abs(r) <= 20 ? "#10b981" : "#f59e0b"}
              strokeWidth="2"
            />
          );
        })}
      </svg>
    </div>
  );
}
