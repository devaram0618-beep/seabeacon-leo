"""
Monte-Carlo simulation of single-pass LEO Doppler positioning (Argos-style) for the
Sea-Beacon design.  Circular orbit, spherical rotating Earth.  All numbers produced here
are SIMULATION-DERIVED expectations, not hardware measurements.
"""
import os
import numpy as np, json
from scipy.optimize import least_squares

MU = 3.986004418e14
RE = 6371.0e3
WE = 7.2921159e-5
C = 299792458.0
F0 = 433.92e6

def sat_ecef(t, alt=850e3, inc=np.deg2rad(98.7), raan=0.0, u0=0.0):
    a = RE + alt
    n = np.sqrt(MU / a**3)
    u = u0 + n * t
    # orbital plane -> ECI
    x_o, y_o = a*np.cos(u), a*np.sin(u)
    ci, si = np.cos(inc), np.sin(inc)
    cr, sr = np.cos(raan), np.sin(raan)
    x = cr*x_o - sr*ci*y_o
    y = sr*x_o + cr*ci*y_o
    z = si*y_o
    # ECI -> ECEF (GMST = WE*t, arbitrary epoch)
    th = WE * t
    c, s = np.cos(th), np.sin(th)
    return np.stack([c*x + s*y, -s*x + c*y, z], axis=-1)

def geo2ecef(lat, lon, h=0.0):
    r = RE + h
    return r*np.array([np.cos(lat)*np.cos(lon), np.cos(lat)*np.sin(lon), np.sin(lat)])

def range_rate(t, p_b, **orb):
    dt = 0.05
    s1 = sat_ecef(t+dt, **orb); s0 = sat_ecef(t-dt, **orb)
    s = sat_ecef(t, **orb)
    rho = np.linalg.norm(s - p_b, axis=-1)
    rho1 = np.linalg.norm(s1 - p_b, axis=-1); rho0 = np.linalg.norm(s0 - p_b, axis=-1)
    return (rho1 - rho0)/(2*dt), rho, s

def elevation(s, p_b):
    d = s - p_b
    up = p_b/np.linalg.norm(p_b)
    return np.degrees(np.arcsin((d @ up)/np.linalg.norm(d, axis=-1)))

def find_pass(lat_deg, lon_deg, target_maxel, f0=F0, inc=np.deg2rad(98.7), alt=850e3):
    """search RAAN so that the max elevation over a pass ~ target_maxel (deg)"""
    p_b = geo2ecef(np.deg2rad(lat_deg), np.deg2rad(lon_deg))
    best = None
    t = np.arange(0, 6*3600, 10.0)
    for raan in np.deg2rad(np.arange(0, 360, 0.25)):
        s = sat_ecef(t, alt=alt, inc=inc, raan=raan)
        el = elevation(s, p_b)
        if el.max() <= 0: continue
        err = abs(el.max() - target_maxel)
        if best is None or err < best[0]:
            best = (err, raan)
    return best[1]

def make_pass(lat_deg, lon_deg, maxel, alt=850e3, inc_deg=98.7, mask=5.0):
    inc = np.deg2rad(inc_deg)
    raan = find_pass(lat_deg, lon_deg, maxel, inc=inc, alt=alt)
    p_b = geo2ecef(np.deg2rad(lat_deg), np.deg2rad(lon_deg))
    t = np.arange(0, 6*3600, 1.0)
    s = sat_ecef(t, alt=alt, inc=inc, raan=raan)
    el = elevation(s, p_b)
    vis = np.where(el > mask)[0]
    kmax = int(np.argmax(el))
    # split visible indices into contiguous segments, pick the one containing kmax
    segs = np.split(vis, np.where(np.diff(vis) != 1)[0] + 1)
    idx = [sg for sg in segs if kmax in sg][0]
    idx = np.array(idx)
    return dict(raan=raan, inc=inc, alt=alt, t=t[idx], el=el[idx], p_b=p_b)

def doppler_model(t, lat, lon, bias, drift, orb, t_ref, f0=F0):
    p = geo2ecef(lat, lon)
    rr, rho, s = range_rate(t, p, alt=orb['alt'], inc=orb['inc'], raan=orb['raan'])
    return -f0*rr/C + bias + drift*(t - t_ref)

def solve(t, f_meas, orb, guess, fit_drift=False, sigma=None, f0=F0):
    t_ref = t.mean()
    def res(x):
        lat, lon, b = x[0], x[1], x[2]
        dr = x[3] if fit_drift else 0.0
        return (doppler_model(t, lat, lon, b, dr, orb, t_ref, f0) - f_meas)/ (sigma if sigma else 1.0)
    x0 = [guess[0], guess[1], 0.0] + ([0.0] if fit_drift else [])
    sol = least_squares(res, x0, x_scale=[1e-3, 1e-3, 100.0] + ([1.0] if fit_drift else []), method='lm')
    J = sol.jac
    cov = np.linalg.pinv(J.T @ J) * (1.0)  # residuals already normalised if sigma given
    return sol.x, cov, sol

def ground_track_mirror(orb, lat, lon, t_mid):
    """Mirror image of beacon position about the sub-satellite ground track (approx.)"""
    # take sat position at mid pass and the velocity direction -> plane containing sat, Earth centre, velocity
    s = sat_ecef(np.array([t_mid]), alt=orb['alt'], inc=orb['inc'], raan=orb['raan'])[0]
    s2 = sat_ecef(np.array([t_mid+1.0]), alt=orb['alt'], inc=orb['inc'], raan=orb['raan'])[0]
    v = s2 - s
    nrm = np.cross(s, v); nrm /= np.linalg.norm(nrm)   # normal of orbital plane (ECEF instantaneous)
    p = geo2ecef(lat, lon)
    pm = p - 2*np.dot(p, nrm)*nrm
    return np.arcsin(pm[2]/np.linalg.norm(pm)), np.arctan2(pm[1], pm[0])

def hdist(lat1, lon1, lat2, lon2):
    p1 = geo2ecef(lat1, lon1); p2 = geo2ecef(lat2, lon2)
    ang = np.arccos(np.clip(np.dot(p1, p2)/(RE*RE), -1, 1))
    return RE*ang

def mc_run(lat_deg, lon_deg, maxel, sigma_f, n_bursts, n_mc=200, bias_sd=3000.0, drift_sd=0.0,
           fit_drift=False, seed=0, f0=F0):
    rng = np.random.default_rng(seed)
    pas = make_pass(lat_deg, lon_deg, maxel)
    t_all, el_all = pas['t'], pas['el']
    lat0, lon0 = np.deg2rad(lat_deg), np.deg2rad(lon_deg)
    errs, nees, sig_pred = [], [], []
    tm = t_all.mean()
    for k in range(n_mc):
        # burst times: periodic with random start inside the visible window
        tb = np.linspace(t_all[0], t_all[-1], n_bursts) + rng.uniform(-1, 1, n_bursts)*0.5
        tb = np.clip(tb, t_all[0], t_all[-1])
        b = rng.normal(0, bias_sd); dr = rng.normal(0, drift_sd) if drift_sd > 0 else 0.0
        f_true = doppler_model(tb, lat0, lon0, b, dr, pas, tb.mean(), f0)
        f_meas = f_true + rng.normal(0, sigma_f, n_bursts)
        # two initial guesses: +-offset perpendicular to track (the Doppler ambiguity)
        mlat, mlon = ground_track_mirror(pas, lat0, lon0, tm)
        # prior: operator region hint ~ 100 km off truth, correct hemisphere
        gl = lat0 + rng.normal(0, 1.0)*np.pi/180; go = lon0 + rng.normal(0, 1.0)*np.pi/180
        x, cov, sol = solve(tb, f_meas, pas, (gl, go), fit_drift=fit_drift, sigma=sigma_f, f0=f0)
        # make sure we landed on the true branch (not the mirror)
        e = hdist(x[0], x[1], lat0, lon0)
        # covariance in metres (E,N) ; lat/lon -> metres
        Jm = np.diag([RE, RE*np.cos(lat0)])
        C_en = Jm @ cov[:2, :2] @ Jm.T
        d = np.array([(x[1]-lon0)*RE*np.cos(lat0), (x[0]-lat0)*RE])
        try:
            ne = float(d @ np.linalg.solve(C_en, d))
        except Exception:
            ne = np.nan
        errs.append(e); nees.append(ne); sig_pred.append(np.sqrt(np.trace(C_en)/2))
    errs = np.array(errs); nees = np.array(nees)
    return dict(maxel=maxel, sigma_f=sigma_f, n=n_bursts,
                rms_km=float(np.sqrt(np.mean(errs**2))/1e3),
                p68_km=float(np.percentile(errs, 68)/1e3), p95_km=float(np.percentile(errs, 95)/1e3),
                med_km=float(np.median(errs)/1e3),
                pred_sig_km=float(np.median(sig_pred)/1e3),
                nees_mean=float(np.nanmean(nees)),
                cover95=float(np.mean(nees < 5.991)),
                pass_len_s=float(t_all[-1]-t_all[0]), el_max=float(el_all.max()))

if __name__ == "__main__":
    lat, lon = 13.0, 82.0   # Bay of Bengal, off Chennai (scenario location)
    out = {"main": [], "sweep_sigma": [], "sweep_el": [], "sweep_n": [], "drift": []}
    # 1) headline case: maxel 40 deg, 30 bursts
    for sf in [2, 5, 10, 20, 50, 100]:
        out["sweep_sigma"].append(mc_run(lat, lon, 40, sf, 30, n_mc=150, seed=1))
        print("sigma", sf, out["sweep_sigma"][-1])
    for me in [10, 20, 40, 60, 80]:
        out["sweep_el"].append(mc_run(lat, lon, me, 10, 30, n_mc=150, seed=2))
        print("maxel", me, out["sweep_el"][-1])
    for nb in [4, 8, 15, 30, 60]:
        out["sweep_n"].append(mc_run(lat, lon, 40, 10, nb, n_mc=150, seed=3))
        print("n", nb, out["sweep_n"][-1])
    # 2) oscillator drift (linear) with and without drift estimation
    for fd in [False, True]:
        r = mc_run(lat, lon, 40, 10, 30, n_mc=150, drift_sd=0.05, fit_drift=fd, seed=4)
        r["fit_drift"] = fd; out["drift"].append(r); print("drift", fd, r)
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"sim_doppler_results.json"), "w"), indent=1)
