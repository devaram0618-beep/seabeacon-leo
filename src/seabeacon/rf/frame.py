"""Beacon frame encode/decode (normative: docs/PROTOCOLS.md). Shared test vectors keep firmware and Python identical.

Payload (20 bytes, big-endian) + CRC-16/CCITT-FALSE (2 bytes) = 22 bytes:
 [0]  flags: bit7 SOS, bit6 GNSS_OK, bit5 LOW_BATT, bit4 ACKED, bit3 HIL, bits2..0 version (=1)
 [1..4]   beacon_id  uint32
 [5..6]   seq        uint16
 [7..10]  utc_s      uint32 seconds since 2026-01-01T00:00:00Z (0 = unknown)
 [11..13] lat        int24, LSB = 360/2**24 degrees
 [14..16] lon        int24, LSB = 360/2**24 degrees
 [17..18] status     bits15..9 hacc_code = ceil(hAcc_m/2) (0..127), bits8..0 reserved (0)
 [19]     train      high nibble = train_idx (0..15), low nibble = train_len (1..15)
"""
from __future__ import annotations

import math
from dataclasses import dataclass

PAYLOAD_LEN = 20
FRAME_LEN = 22
VERSION = 1
LSB_DEG = 360.0 / (1 << 24)

def crc16_ccitt_false(data: bytes, init: int = 0xFFFF) -> int:
    crc = init
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc

def _i24(v: int) -> bytes:
    if not -(1 << 23) <= v < (1 << 23): raise ValueError("int24 out of range")
    return (v & 0xFFFFFF).to_bytes(3, "big")

def _from_i24(b: bytes) -> int:
    v = int.from_bytes(b, "big")
    return v - (1 << 24) if v & 0x800000 else v

@dataclass
class Frame:
    beacon_id: int
    seq: int
    utc_s: int = 0
    lat: float | None = None        # degrees; None -> 0.0 with gnss_ok False
    lon: float | None = None
    hacc_m: float | None = None
    sos: bool = True
    gnss_ok: bool = False
    low_batt: bool = False
    acked: bool = False
    hil: bool = False
    train_idx: int = 0
    train_len: int = 1

def encode(f: Frame) -> bytes:
    flags = (f.sos << 7) | (f.gnss_ok << 6) | (f.low_batt << 5) | (f.acked << 4) | (f.hil << 3) | VERSION
    # normative: when gnss_ok is False the position and accuracy fields are transmitted as zero
    lat = round((f.lat or 0.0) / LSB_DEG) if f.gnss_ok else 0; lon = round((f.lon or 0.0) / LSB_DEG) if f.gnss_ok else 0
    hcode = 0 if (f.hacc_m is None or not f.gnss_ok) else min(127, math.ceil(f.hacc_m / 2.0))
    status = (hcode << 9) & 0xFFFF
    train = ((f.train_idx & 0xF) << 4) | (f.train_len & 0xF)
    p = bytes([flags]) + f.beacon_id.to_bytes(4, "big") + f.seq.to_bytes(2, "big") + f.utc_s.to_bytes(4, "big") \
        + _i24(lat) + _i24(lon) + status.to_bytes(2, "big") + bytes([train])
    assert len(p) == PAYLOAD_LEN
    return p + crc16_ccitt_false(p).to_bytes(2, "big")

def decode(raw: bytes) -> Frame | None:
    """Return Frame, or None if length/CRC/version invalid."""
    if len(raw) != FRAME_LEN: return None
    p, crc = raw[:PAYLOAD_LEN], int.from_bytes(raw[PAYLOAD_LEN:], "big")
    if crc16_ccitt_false(p) != crc: return None
    fl = p[0]
    if (fl & 0x07) != VERSION: return None
    status = int.from_bytes(p[17:19], "big")
    hcode = status >> 9
    gnss_ok = bool(fl & 0x40)
    return Frame(beacon_id=int.from_bytes(p[1:5], "big"), seq=int.from_bytes(p[5:7], "big"), utc_s=int.from_bytes(p[7:11], "big"),
                 lat=_from_i24(p[11:14]) * LSB_DEG if gnss_ok else None, lon=_from_i24(p[14:17]) * LSB_DEG if gnss_ok else None,
                 hacc_m=float(hcode * 2) if gnss_ok else None, sos=bool(fl & 0x80), gnss_ok=gnss_ok, low_batt=bool(fl & 0x20),
                 acked=bool(fl & 0x10), hil=bool(fl & 0x08), train_idx=p[19] >> 4, train_len=p[19] & 0xF)
