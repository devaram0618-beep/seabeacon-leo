import numpy as np, json
import sim_doppler as sd
FSTEP = 32e6/2**19
def run(maxel, sigma, n, quant, n_mc=120, dither=False, bias_sd=3000.0, seed=0):
    rng=np.random.default_rng(seed); lat,lon=13.0,82.0
    pas=sd.make_pass(lat,lon,maxel); t_all=pas['t']; lat0,lon0=np.deg2rad(lat),np.deg2rad(lon)
    # along-track unit vector in beacon ENU at mid pass
    tm=t_all.mean(); s0=sd.sat_ecef(np.array([tm]),alt=pas['alt'],inc=pas['inc'],raan=pas['raan'])[0]
    s1=sd.sat_ecef(np.array([tm+30.0]),alt=pas['alt'],inc=pas['inc'],raan=pas['raan'])[0]
    v=s1-s0; E=np.array([-np.sin(lon0),np.cos(lon0),0]); N=np.array([-np.sin(lat0)*np.cos(lon0),-np.sin(lat0)*np.sin(lon0),np.cos(lat0)])
    a=np.array([v@E,v@N]); a/=np.linalg.norm(a); c=np.array([-a[1],a[0]])
    ea=[];ec=[];eh=[]
    for k in range(n_mc):
        tb=np.linspace(t_all[0],t_all[-1],n)
        b=rng.normal(0,bias_sd)
        fd=sd.doppler_model(tb,lat0,lon0,0.0,0.0,pas,tb.mean())
        if quant:
            if dither:
                u=fd/FSTEP; fl=np.floor(u); fd=(fl+(rng.random(n)<(u-fl)))*FSTEP
            else: fd=np.round(fd/FSTEP)*FSTEP
        fm=fd+b+rng.normal(0,sigma,n)
        gl=lat0+rng.normal(0,1.0)*np.pi/180; go=lon0+rng.normal(0,1.0)*np.pi/180
        x,cov,sol=sd.solve(tb,fm,pas,(gl,go),fit_drift=False,sigma=max(sigma,17.6 if quant else sigma))
        d=np.array([(x[1]-lon0)*sd.RE*np.cos(lat0),(x[0]-lat0)*sd.RE])
        ea.append(d@a); ec.append(d@c); eh.append(np.linalg.norm(d))
    ea,ec,eh=map(np.array,(ea,ec,eh))
    return dict(maxel=maxel,sigma=sigma,n=n,quant=quant,dither=dither,bias_km=float(np.hypot(ea.mean(),ec.mean())/1e3),rms_km=float(np.sqrt(np.mean(eh**2))/1e3),p95_km=float(np.percentile(eh,95)/1e3),
                sd_along_km=float(ea.std()/1e3),sd_cross_km=float(ec.std()/1e3),pass_len_s=float(t_all[-1]-t_all[0]))
if __name__=='__main__':
    out=[]
    for sigma in (5,10,20):
        for mode in ('none','round','dither'):
            for n in (30,60):
                r=run(40,sigma,n,mode!='none',dither=(mode=='dither')); r['mode']=mode; out.append(r)
                print(mode,sigma,n,{k:round(v,2) for k,v in r.items() if k in ('rms_km','p95_km','bias_km','sd_along_km','sd_cross_km')})
    pas=sd.make_pass(13.0,82.0,40); lat0,lon0=np.deg2rad(13.0),np.deg2rad(82.0)
    mlat,mlon=sd.ground_track_mirror(pas,lat0,lon0,pas['t'].mean())
    json.dump({"runs":out,"ab_km":float(sd.hdist(lat0,lon0,mlat,mlon)/1e3),"fstep":FSTEP,"quant_sigma":FSTEP/np.sqrt(12)},open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'sim_q_results.json'),'w'),indent=1)
