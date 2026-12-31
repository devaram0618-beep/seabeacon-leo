"""EKF drift tracker (M10, spec section 10): state [E, N, bE, bN], Joseph-form update, full 2x2 R."""
from __future__ import annotations

import numpy as np

from seabeacon.common.config import EkfCfg
from seabeacon.common.geo import enu_to_latlon, latlon_to_enu
from seabeacon.common.types import Fix, GnssFix, TrackState
from seabeacon.drift.env_service import EnvProvider
from seabeacon.drift.leeway import LeewayClass, leeway_velocity


class EKF:
    """Extended Kalman Filter tracking drifting target position + unmodelled velocity bias."""

    def __init__(
        self,
        cfg: EkfCfg,
        *,
        beacon_id: int,
        ref_lat_deg: float,
        ref_lon_deg: float,
        t_utc: float,
        leeway_class: LeewayClass,
        init_cov_en_m2: np.ndarray | None = None,
        init_east_m: float = 0.0,
        init_north_m: float = 0.0,
    ) -> None:
        self.cfg = cfg
        self.beacon_id = beacon_id
        self.ref_lat_deg = ref_lat_deg
        self.ref_lon_deg = ref_lon_deg
        self.t_utc = t_utc
        self.leeway_class = leeway_class
        self.x = np.array([init_east_m, init_north_m, 0.0, 0.0], dtype=float)
        c0 = np.diag([15.0**2, 15.0**2]) if init_cov_en_m2 is None else np.asarray(init_cov_en_m2, dtype=float)
        self.P = np.zeros((4, 4), dtype=float)
        self.P[:2, :2] = c0
        self.P[2, 2] = cfg.p0_bias_mps**2
        self.P[3, 3] = cfg.p0_bias_mps**2
        self.last_vel = (0.0, 0.0)
        self.consecutive_rejects = 0
        self.discontinuities = 0

    def _model_vel(self, t_utc: float, east_m: float, north_m: float, env: EnvProvider) -> np.ndarray:
        lat, lon, _ = enu_to_latlon(east_m, north_m, self.ref_lat_deg, self.ref_lon_deg)
        ev = env.sample(t_utc, float(lat), float(lon))
        u, v = leeway_velocity(ev.u_c, ev.v_c, ev.u_w, ev.v_w, self.leeway_class, sign=0.0)
        return np.array([u, v], dtype=float)

    def _jac_vel(self, t_utc: float, east_m: float, north_m: float, env: EnvProvider, eps_m: float = 50.0) -> np.ndarray:
        v0 = self._model_vel(t_utc, east_m, north_m, env)
        vx = self._model_vel(t_utc, east_m + eps_m, north_m, env)
        vy = self._model_vel(t_utc, east_m, north_m + eps_m, env)
        return np.column_stack([(vx - v0) / eps_m, (vy - v0) / eps_m])

    def predict(self, target_t_utc: float, env: EnvProvider) -> TrackState:
        """Propagate state forward to target_t_utc in sub-steps <= cfg.step_s."""
        while target_t_utc - self.t_utc > 1e-6:
            dt = min(self.cfg.step_s, target_t_utc - self.t_utc)
            scale = dt / self.cfg.step_s
            v_model = self._model_vel(self.t_utc, float(self.x[0]), float(self.x[1]), env)
            v_tot = v_model + self.x[2:]
            jac = self._jac_vel(self.t_utc, float(self.x[0]), float(self.x[1]), env)
            f_mat = np.eye(4, dtype=float)
            f_mat[:2, :2] += jac * dt
            f_mat[:2, 2:] = np.eye(2, dtype=float) * dt
            self.x[:2] = self.x[:2] + v_tot * dt
            q_pos = (self.cfg.q_pos_m**2) * scale
            q_b = (self.cfg.q_bias_mps**2) * scale
            q_mat = np.diag([q_pos, q_pos, q_b, q_b])
            self.P = f_mat @ self.P @ f_mat.T + q_mat
            self.P = 0.5 * (self.P + self.P.T)
            self.t_utc += dt
            self.last_vel = (float(v_tot[0]), float(v_tot[1]))
        return self.state()

    def update(self, fix: Fix | GnssFix, *, gate: bool = True) -> tuple[TrackState, bool, float]:
        """Joseph-form Kalman update with full 2x2 measurement covariance R.

        Returns (TrackState, accepted, nis_chi2).
        """
        east, north, _ = latlon_to_enu(fix.lat, fix.lon, self.ref_lat_deg, self.ref_lon_deg)
        z = np.array([float(east), float(north)], dtype=float)
        if isinstance(fix, GnssFix):
            r_mat = np.eye(2, dtype=float) * (max(fix.hacc_m, 1.0) ** 2)
        else:
            r_mat = np.asarray(fix.cov_en_m2, dtype=float) * self.cfg.c_ekf
            r_mat = 0.5 * (r_mat + r_mat.T)

        h_mat = np.array([[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]], dtype=float)
        nu = z - h_mat @ self.x
        s_mat = h_mat @ self.P @ h_mat.T + r_mat
        nis = float(nu @ np.linalg.solve(s_mat, nu))

        discontinuity = False
        if gate and nis > self.cfg.gate_chi2:
            self.consecutive_rejects += 1
            if self.consecutive_rejects >= 3:
                # Re-initialise from latest valid fix on persistent divergence (spec section 17)
                self.x = np.array([z[0], z[1], 0.0, 0.0], dtype=float)
                self.P = np.zeros((4, 4), dtype=float)
                self.P[:2, :2] = r_mat
                self.P[2, 2] = self.cfg.p0_bias_mps**2
                self.P[3, 3] = self.cfg.p0_bias_mps**2
                self.consecutive_rejects = 0
                self.discontinuities += 1
                discontinuity = True
                return self.state(discontinuity=discontinuity), True, nis
            return self.state(discontinuity=False), False, nis

        self.consecutive_rejects = 0
        k_mat = self.P @ h_mat.T @ np.linalg.inv(s_mat)
        self.x = self.x + k_mat @ nu
        i_mat = np.eye(4, dtype=float)
        ikh = i_mat - k_mat @ h_mat
        self.P = ikh @ self.P @ ikh.T + k_mat @ r_mat @ k_mat.T
        self.P = 0.5 * (self.P + self.P.T)
        return self.state(discontinuity=discontinuity), True, nis

    def state(self, *, discontinuity: bool = False) -> TrackState:
        lat, lon, _ = enu_to_latlon(float(self.x[0]), float(self.x[1]), self.ref_lat_deg, self.ref_lon_deg)
        return TrackState(
            beacon_id=self.beacon_id,
            t_utc=self.t_utc,
            x=self.x.copy(),
            P=self.P.copy(),
            lat=float(lat),
            lon=float(lon),
            ve_mps=self.last_vel[0],
            vn_mps=self.last_vel[1],
            discontinuity=discontinuity,
        )
