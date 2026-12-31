"""Independent RTL-SDR CW carrier/drift monitor (M18, spec §6/Q5).

Captures complex IQ at 240 kS/s (when pyrtlsdr + dongle are present) and estimates tone offset
via Hann-windowed FFT with parabolic interpolation followed by unwrapped phase linear regression.
Fails cleanly when pyrtlsdr/hardware is missing; supports --virtual self-check on synthetic IQ.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

import numpy as np

SAMPLE_RATE_HZ = 240_000.0


def estimate_tone_offset_hz(iq: np.ndarray, fs_hz: float = SAMPLE_RATE_HZ) -> dict[str, float]:
    """Estimate single CW tone offset (Hz) by windowed FFT + parabolic interp + phase regression."""
    x = np.asarray(iq, dtype=np.complex128)
    n = len(x)
    if n < 64:
        raise ValueError("Need at least 64 IQ samples")
    win = np.hanning(n)
    spec = np.fft.fftshift(np.fft.fft(x * win))
    mag = np.abs(spec)
    k = int(np.argmax(mag))
    # Log-magnitude parabolic interpolation around peak bin
    if 0 < k < n - 1:
        a = np.log(max(float(mag[k - 1]), 1e-18))
        b = np.log(max(float(mag[k]), 1e-18))
        c = np.log(max(float(mag[k + 1]), 1e-18))
        denom = a - 2.0 * b + c
        delta = 0.5 * (a - c) / denom if abs(denom) > 1e-12 else 0.0
    else:
        delta = 0.0
    f_fft = ((k + delta) - n / 2.0) * (fs_hz / n)

    # Mix down to near baseband and refine via unwrapped phase slope
    t = np.arange(n, dtype=float) / fs_hz
    mixed = x * np.exp(-1j * 2.0 * np.pi * f_fft * t)
    # Smooth lightly if noisy (moving average over 8 samples)
    blk = max(1, min(16, n // 256))
    if blk > 1:
        m_trim = (n // blk) * blk
        mixed_d = np.mean(mixed[:m_trim].reshape(-1, blk), axis=1)
        t_d = np.mean(t[:m_trim].reshape(-1, blk), axis=1)
    else:
        mixed_d = mixed
        t_d = t
    phase = np.unwrap(np.angle(mixed_d))
    slope, _ = np.polyfit(t_d, phase, 1)
    f_fine = f_fft + float(slope) / (2.0 * np.pi)
    noise_floor = float(np.median(mag))
    snr_db = 20.0 * np.log10(max(float(mag[k]), 1e-12) / max(noise_floor, 1e-12))
    peak_amp = float(np.max(np.abs(x)))
    return {
        "f_fft_hz": float(f_fft),
        "f_hz": float(f_fine),
        "snr_db": float(snr_db),
        "peak_amp": peak_amp,
        "clipped": bool(peak_amp >= 0.98),
    }


def run_sdr_monitor(
    center_hz: float = 433_920_000.0,
    captures: int = 10,
    block_samples: int = 65536,
    *,
    virtual: bool = False,
    out_path: pathlib.Path | None = None,
) -> dict:
    records = []
    if virtual:
        rng = np.random.default_rng(77)
        true_offset = 1432.65
        t_block = np.arange(block_samples) / SAMPLE_RATE_HZ
        for i in range(captures):
            drift = 0.02 * i
            sig = 0.35 * np.exp(1j * 2.0 * np.pi * (true_offset + drift) * t_block)
            noise = 0.02 * (rng.normal(size=block_samples) + 1j * rng.normal(size=block_samples))
            est = estimate_tone_offset_hz(sig + noise, SAMPLE_RATE_HZ)
            records.append(
                {
                    "t_host": time.monotonic(),
                    "center_hz": center_hz,
                    "offset_hz": est["f_hz"],
                    "true_offset_hz_virtual": true_offset + drift,
                    "snr_db": est["snr_db"],
                    "clipped": est["clipped"],
                }
            )
        label = "VIRTUAL"
    else:
        try:
            from rtlsdr import RtlSdr  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "pyrtlsdr is not installed. Install optional extra `pip install -e .[sdr]` and connect an RTL-SDR, "
                "or run with --virtual for software estimator verification."
            ) from exc
        sdr = RtlSdr()
        try:
            sdr.sample_rate = SAMPLE_RATE_HZ
            sdr.center_freq = center_hz
            sdr.gain = 10  # low gain to avoid clipping per docs/HARDWARE.md
            for _ in range(captures):
                iq = sdr.read_samples(block_samples)
                est = estimate_tone_offset_hz(iq, SAMPLE_RATE_HZ)
                records.append(
                    {
                        "t_host": time.monotonic(),
                        "center_hz": center_hz,
                        "offset_hz": est["f_hz"],
                        "snr_db": est["snr_db"],
                        "clipped": est["clipped"],
                    }
                )
        finally:
            sdr.close()
        label = "MEASURED"

    out = {"tool": "sdr_cw_monitor", "label": label, "sample_rate_hz": SAMPLE_RATE_HZ, "records": records}
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--virtual", action="store_true")
    ap.add_argument("--center-hz", type=float, default=433_920_000.0)
    ap.add_argument("--captures", type=int, default=10)
    ap.add_argument("--out", default="data/runs/bench/sdr_cw_results.json")
    args = ap.parse_args()
    try:
        res = run_sdr_monitor(args.center_hz, args.captures, virtual=args.virtual, out_path=pathlib.Path(args.out))
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
