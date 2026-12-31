"""
Synthetic-ocean experiment: EKF drift tracker + leeway ensemble forecast.
Truth and forecast environments are SYNTHETIC; leeway coefficients are ILLUSTRATIVE
(not the USCG/OpenDrift table values).  Results = expected behaviour of the algorithm
under stated assumptions, NOT field results.
"""
import os
import numpy as np, json
rng_global = np.random.default_rng(7)
DT = 300.0            # s
T_END = 24*3600.0
NSTEP = int(T_END/DT)
CHI2_95 = 5.991

def wind(t, p):         # truth wind (toward-vector), p = dict of per-run params
    spd = p['w0'] + 2.0*np.sin(2*np.pi*t/86400.0 + p['ph'])
    ang = np.deg2rad(p['wdir'] + 25*np.sin(2*np.pi*t/(1.5*86400.0)))   # direction wind blows TOWARD (math angle from +x)
    return spd*np.array([np.cos(ang), np.sin(ang)])

def current(t, x, p):   # truth current
    tide = 0.10*np.array([np.cos(2*np.pi*t/44712.0), np.sin(2*np.pi*t/44712.0)])
    base = np.array(p['c0'])
    grad = 2e-7*np.array([x[..., 1], -x[..., 0]]).T if np.ndim(x) > 1 else 2e-7*np.array([x[1], -x[0]])
    return base + tide + grad

def leeway(wv, dw, cw, sgn):
    s = np.linalg.norm(wv)
    if s < 1e-9: return np.zeros(2)
    u = wv/s; n = np.array([-u[1], u[0]])
    return (dw*s)*u + sgn*(cw*s)*n

def make_run(rng):
    truth = dict(w0=rng.uniform(5, 10), ph=rng.uniform(0, 2*np.pi), wdir=rng.uniform(0, 90),
                 c0=(rng.uniform(0.05, 0.35), rng.uniform(-0.1, 0.2)),
                 dw=rng.normal(0.030, 0.006), cw=abs(rng.normal(0.010, 0.003)))
    # forecast errors (what the model "believes")
    fc = dict(w0=truth['w0'] + rng.normal(0, 1.5), ph=truth['ph'], wdir=truth['wdir'] + rng.normal(0, 15),
              c0=(truth['c0'][0] + rng.normal(0, 0.07), truth['c0'][1] + rng.normal(0, 0.07)),
              dw=0.030, cw=0.010)
    return truth, fc

def model_vel(t, x, fc, sgn=0.0):
    """nominal model velocity (no crosswind sign -> use sgn=0), vectorised over x (N,2)"""
    x = np.atleast_2d(x)
    out = np.zeros_like(x)
    wv = wind(t, fc)
    c = current(t, x, fc)
    out[:] = c + leeway(wv, fc['dw'], fc['cw'], 0.0)
    return out

def true_traj(truth, rng):
    x = np.zeros(2); X = [x.copy()]
    sgn = rng.choice([-1, 1])
    for k in range(NSTEP):
        t = k*DT
        if rng.random() < 0.04*DT/3600.0: sgn = -sgn
        v = current(t, x, truth) + leeway(wind(t, truth), truth['dw'], truth['cw'], sgn)
        x = x + v*DT + rng.normal(0, 8.0, 2)         # small turbulent diffusion
        X.append(x.copy())
    return np.array(X)

def jac_model(t, x, fc, eps=50.0):
    f0 = model_vel(t, x, fc)[0]
    J = np.zeros((2, 2))
    for i in range(2):
        dx = np.zeros(2); dx[i] = eps
        J[:, i] = (model_vel(t, x+dx, fc)[0] - f0)/eps
    return J

class EKF:
    def __init__(self, x0, sig0, fc):
        self.x = np.r_[x0, 0.0, 0.0]
        self.P = np.diag([sig0**2, sig0**2, 0.10**2, 0.10**2])
        self.fc = fc
        self.q_pos = 15.0**2
        self.q_b = (0.0035)**2     # m/s random-walk std per 5-min step
    def predict(self, t):
        v = model_vel(t, self.x[:2], self.fc)[0] + self.x[2:]
        J = jac_model(t, self.x[:2], self.fc)
        F = np.eye(4); F[:2, :2] += J*DT; F[:2, 2:] = np.eye(2)*DT
        self.x[:2] = self.x[:2] + v*DT
        Q = np.diag([self.q_pos, self.q_pos, self.q_b, self.q_b])
        self.P = F @ self.P @ F.T + Q
    def update(self, z, R):
        H = np.zeros((2, 4)); H[0, 0] = H[1, 1] = 1.0
        S = H @ self.P @ H.T + R*np.eye(2)
        K = self.P @ H.T @ np.linalg.inv(S)
        self.x = self.x + K @ (z - H @ self.x)
        I = np.eye(4)
        self.P = (I - K@H) @ self.P @ (I - K@H).T + K @ (R*np.eye(2)) @ K.T

def ensemble_forecast(ekf, t0, t1, fc, n=300, rng=None):
    L = np.linalg.cholesky(ekf.P + 1e-9*np.eye(4))
    s = ekf.x + (L @ rng.normal(size=(4, n))).T
    X = s[:, :2].copy(); B = s[:, 2:].copy()
    sgn = rng.choice([-1, 1], n)
    k0 = int(round(t0/DT)); k1 = int(round(t1/DT))
    for k in range(k0, k1):
        t = k*DT
        flip = rng.random(n) < 0.04*DT/3600.0
        sgn = np.where(flip, -sgn, sgn)
        wv = wind(t, fc); sp = np.linalg.norm(wv); u = wv/sp; nrm = np.array([-u[1], u[0]])
        lw = (fc['dw']*sp)*u[None, :] + (sgn[:, None])*(fc['cw']*sp)*nrm[None, :]
        c = current(t, X, fc)
        X = X + (c + lw + B)*DT + rng.normal(0, 8.0, X.shape)
        B = B + rng.normal(0, 0.0035, B.shape)
    return X

def run_one(seed, t_loss=3*3600.0, with_doppler=True, sig_gnss=10.0, sig_dop=1500.0, pass_period=100*60.0):
    rng = np.random.default_rng(seed)
    truth, fc = make_run(rng)
    X = true_traj(truth, rng)
    # baseline A: last-known position (origin) held static; baseline B: model-only drift from origin
    xb = np.zeros(2); XB = [xb.copy()]
    for k in range(NSTEP):
        xb = xb + model_vel(k*DT, xb, fc)[0]*DT; XB.append(xb.copy())
    XB = np.array(XB)
    out = {}
    for tag, dop in (("gnss_only", False), ("gnss_doppler", True)):
        ekf = EKF(np.zeros(2) + rng.normal(0, 10, 2), 15.0, fc)
        r2 = np.random.default_rng(seed + 1000)
        snaps = {}
        nextpass = t_loss + 20*60.0
        for k in range(1, NSTEP+1):
            t = k*DT
            ekf.predict(t - DT)
            if t <= t_loss and (k % 2 == 0):            # GNSS fix every 10 min
                ekf.update(X[k] + r2.normal(0, sig_gnss, 2), sig_gnss**2)
            elif dop and t > t_loss and t >= nextpass:    # Doppler fix per LEO pass
                ekf.update(X[k] + r2.normal(0, sig_dop, 2), sig_dop**2)
                nextpass += pass_period * r2.uniform(0.7, 1.3)
            for hh in (6, 12, 24):
                if k == int(hh*3600/DT):
                    snaps[hh] = (ekf.x.copy(), ekf.P.copy())
        # search areas at horizons: forecast from the t_loss+1h state? -> use state at t_last_obs and propagate ensemble to T
        res = {}
        for hh in (6, 12, 24):
            xhat, P = snaps[hh]
            err = np.linalg.norm(xhat[:2] - X[int(hh*3600/DT)])
            res[hh] = dict(err=err)
        # ensemble search area at 24h forecast issued at t_loss (what SAR sees when GNSS dies) + any Doppler updates not included
        res['ens'] = {}
        for hh in (12, 24):
            ek2 = EKF(np.zeros(2), 15.0, fc)
            r3 = np.random.default_rng(seed + 2000)
            ek2.x = np.r_[np.zeros(2), 0, 0].astype(float)
            ek2.P = np.diag([15.0**2, 15.0**2, 0.1**2, 0.1**2])
            nextpass = t_loss + 20*60.0
            tissue = None
            for k in range(1, int(hh*3600/DT)+1):
                t = k*DT
                ek2.predict(t - DT)
                if t <= t_loss and (k % 2 == 0):
                    ek2.update(X[k] + r3.normal(0, sig_gnss, 2), sig_gnss**2)
                elif dop and t > t_loss and t >= nextpass:
                    ek2.update(X[k] + r3.normal(0, sig_dop, 2), sig_dop**2)
                    nextpass += pass_period * r3.uniform(0.7, 1.3)
            # forecast ahead 6 h from the latest state (lead-time forecast used for planning)
            tgt = min(hh*3600 + 6*3600, T_END)
            Xe = ensemble_forecast(ek2, hh*3600.0, tgt, fc, n=300, rng=r3)
            mu = Xe.mean(0); S = np.cov(Xe.T)
            truth_pos = X[int(round(tgt/DT))]
            d2 = (truth_pos - mu) @ np.linalg.solve(S, truth_pos - mu)
            area = np.pi*CHI2_95*np.sqrt(np.linalg.det(S))/1e6   # km2
            res['ens'][hh] = dict(area=area, inside=bool(d2 <= CHI2_95), tgt_h=tgt/3600.0)
        out[tag] = res
    out['err_static'] = {hh: float(np.linalg.norm(X[int(hh*3600/DT)])) for hh in (6, 12, 24)}
    out['err_modelonly'] = {hh: float(np.linalg.norm(XB[int(hh*3600/DT)] - X[int(hh*3600/DT)])) for hh in (6, 12, 24)}
    return out, X, XB

if __name__ == "__main__":
    M = 120
    agg = {}
    for s in range(M):
        o, X, XB = run_one(s)
        for tag in ('gnss_only', 'gnss_doppler'):
            for hh in (6, 12, 24):
                agg.setdefault((tag, 'err', hh), []).append(o[tag][hh]['err'])
            for hh in (12, 24):
                agg.setdefault((tag, 'area', hh), []).append(o[tag]['ens'][hh]['area'])
                agg.setdefault((tag, 'inside', hh), []).append(o[tag]['ens'][hh]['inside'])
        for hh in (6, 12, 24):
            agg.setdefault(('static', 'err', hh), []).append(o['err_static'][hh])
            agg.setdefault(('modelonly', 'err', hh), []).append(o['err_modelonly'][hh])
    summ = {}
    for k, v in agg.items():
        v = np.array(v, float)
        if k[1] == 'inside': summ[str(k)] = float(v.mean())
        else: summ[str(k)] = dict(median=float(np.median(v)), p90=float(np.percentile(v, 90)), mean=float(v.mean()))
    json.dump(summ, open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'sim_drift_results.json'), 'w'), indent=1)
    for k, v in summ.items(): print(k, v)
    # example run for plotting
    o, X, XB = run_one(11)
    np.savez(os.path.join(os.path.dirname(os.path.abspath(__file__)),'drift_example.npz'), X=X, XB=XB)
