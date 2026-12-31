# Reference simulations (SIMULATED results)
These scripts produced the SIMULATED numbers quoted in the documents. They are simplified (circular orbit, spherical Earth, no ephemeris/timing error, assumed noise) and are the reference for the Monte Carlo acceptance tests, not production code.
- `sim_doppler.py`: orbit, Doppler model, least-squares fix, Monte Carlo (error versus frequency noise, elevation, number of epochs).
- `sim_q.py`: effect of the 61.035 Hz RegFrf step (rounding, dithering, packet trains); along-track and cross-track errors. Needs `sim_doppler.py`.
- `sim_drift.py`: synthetic ocean, EKF with bias state, leeway ensemble, comparison of four configurations. Leeway coefficients inside are ILLUSTRATIVE, not the published values.
- `calc_link_energy.py`: link budget to a real LEO satellite and energy-budget arithmetic (assumed values).
Run: `python sim_doppler.py`, `python sim_q.py`, `python sim_drift.py` (each writes JSON next to the script).
