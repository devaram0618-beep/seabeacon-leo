import numpy as np, json
Re=6371e3; h=850e3; c=299792458.0; f=433.92e6
def slant(el):
    e=np.radians(el); return -Re*np.sin(e)+np.sqrt((Re*np.sin(e))**2+h*h+2*Re*h)
def fspl(R): return 20*np.log10(4*np.pi*R*f/c)
out={}
for el in (5,10,20,40,90):
    R=slant(el); out[f"R_{el}"]=R/1e3; out[f"FSPL_{el}"]=fspl(R)
# link budget (assumptions)
def cn0(Pt_dbm, el, Gt=-2.0, Gr=3.0, Lpol=3.0, Latm=1.0, NF=3.0):
    N0=-174+NF
    return Pt_dbm+Gt-fspl(slant(el))-Lpol-Latm+Gr-N0
BR=1200.0
req_ebn0=12.3   # non-coherent orthogonal BFSK, BER 1e-4 (0.5 exp(-x/2)); theory
req_cn0=req_ebn0+10*np.log10(BR)
out['req_cn0']=req_cn0
for Pt in (20,27,37):
    for el in (5,10,20,40,90):
        out[f"CN0_{Pt}_{el}"]=cn0(Pt,el); out[f"margin_{Pt}_{el}"]=cn0(Pt,el)-req_cn0
# doppler magnitude
vsat=np.sqrt(3.986004418e14/(Re+h)); out['vsat']=vsat
for el in (5,):
    R=slant(el)
# max doppler approx f*v*cos(angle)/c ; compute properly with geometry at horizon: v_r = v * Re*cos(el)/(Re+h)
for el in (5,10):
    e=np.radians(el); vr=vsat*Re*np.cos(e)/(Re+h); out[f"fd_max_{el}"]=f*vr/c
# TCA rate overhead
out['fdot_overhead']=f*(vsat**2/h)/c
# CRLB freq estimate
T=0.25
for cn0db in (25,30,40):
    cn=10**(cn0db/10); out[f"crlb_{cn0db}"]=np.sqrt(6/((2*np.pi)**2*cn*T**3))
# energy budget
V=3.3
burst_t=0.27; I_burst=0.170  # A (SX1278 +20 dBm ~120 mA typ + ESP32 ~50 mA)  -- ASSUMPTION to verify
q_burst_mAh=burst_t*I_burst/3.6
gnss_t=5.0; I_gnss=0.030
q_gnss_mAh=gnss_t*I_gnss/3.6
out['q_burst_mAh']=q_burst_mAh; out['q_gnss_mAh']=q_gnss_mAh
def per_day(burst_period_s, gnss_period_s, I_sleep_A):
    nb=86400/burst_period_s; ng=86400/gnss_period_s
    return nb*q_burst_mAh+ng*q_gnss_mAh+I_sleep_A*24*1000
for name,(bp,gp,Is) in {"bare_module_60s_10min":(60,600,150e-6),"bare_module_300s_10min":(300,600,150e-6),"devboard_60s_10min":(60,600,6.5e-3)}.items():
    d=per_day(bp,gp,Is); out[f"mAh_day_{name}"]=d
    out[f"days_{name}_3000mAh_derate0.6"]=3000*0.6/d
json.dump(out,open('calc.json','w'),indent=1)
for k,v in out.items(): print(k, round(v,3))
