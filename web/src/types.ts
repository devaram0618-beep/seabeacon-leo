export interface FixRow {
  beacon_id: number;
  t_utc: number;
  source: "gnss" | "doppler";
  lat: number;
  lon: number;
  cov_en_m2: number[][];
  sig_along_m: number;
  sig_cross_m: number;
  ambiguity: string;
  alt: [number, number] | null;
  quality: Record<string, unknown>;
}

export interface EpochRow {
  beacon_id: number;
  epoch_key: number;
  t_orbit: number;
  f_hz: number;
  sigma_hz: number;
  n_packets: number;
  train_len: number;
}

export interface PacketRow {
  t_host: number;
  beacon_id: number;
  seq: number;
  ok: number;
  fei_hz: number;
  rssi: number;
  snr: number;
  gnss_ok: number;
  train_idx: number;
  train_len: number;
  hex: string;
}

export interface TrackRow {
  t_utc: number;
  lat: number;
  lon: number;
  ve: number;
  vn: number;
  be: number;
  bn: number;
}

export interface AlertRow {
  beacon_id: number;
  t_utc: number;
  level: "DETECTED" | "LOCATED" | "TRACKED";
  message: string;
  ack_state: string;
}

export interface ForecastSummaryItem {
  lead_h: number;
  area_km2: number;
  env_source: string;
  n_particles: number;
}

export interface StateResponse {
  mode: string;
  run_id: string | null;
  running: boolean;
  last_packet: PacketRow | null;
  latest_doppler_fix: FixRow | null;
  latest_gnss_fix: FixRow | null;
  latest_track: TrackRow | null;
  forecast_summary: ForecastSummaryItem[];
  alerts: AlertRow[];
  link_stats: {
    total_rx: number;
    ok_packets: number;
    bad_crc_packets: number;
    per: number;
  };
  env_source: string;
  stale: boolean;
  honesty: {
    radio_link: string;
    satellite_doppler: string;
    ocean_drift: string;
    ml_used: boolean;
    band: string;
  };
}

export interface ForecastResponse {
  run_id: string;
  forecast: {
    lead_h: number;
    area_km2: number;
    env_source: string;
    n_particles: number;
    geojson: GeoJSON.FeatureCollection;
    ellipse: { ring_lonlat?: [number, number][] };
  };
}

export interface MetricsResponse {
  run_id: string;
  metrics: {
    label: string;
    orbit_name?: string;
    orbit_source?: string;
    max_elev_deg?: number;
    duty_cycle_pct?: number;
    n_packets: number;
    n_epochs: number;
    per_total: number;
    doppler_rms_m: number | null;
    doppler_cep50_m: number | null;
    doppler_cep95_m: number | null;
    gnss_rms_m: number | null;
    nees_raw_mean: number | null;
    coverage_95_inflated: number | null;
    search_area_95_km2: Record<string, number>;
    honesty_note: string;
  };
}
