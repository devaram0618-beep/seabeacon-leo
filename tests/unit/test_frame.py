import random

from seabeacon.rf.frame import FRAME_LEN, LSB_DEG, Frame, crc16_ccitt_false, decode, encode


def test_crc_check_value():
    assert crc16_ccitt_false(b"123456789") == 0x29B1   # standard CRC-16/CCITT-FALSE check value

def test_roundtrip_with_gnss():
    f = Frame(beacon_id=1, seq=57, utc_s=344201912, lat=13.00412, lon=82.00267, hacc_m=6.5, gnss_ok=True, hil=True, train_idx=2, train_len=4)
    raw = encode(f); assert len(raw) == FRAME_LEN
    g = decode(raw)
    assert g and g.seq == 57 and g.gnss_ok and g.hil and (g.train_idx, g.train_len) == (2, 4)
    assert abs(g.lat - 13.00412) <= LSB_DEG and abs(g.lon - 82.00267) <= LSB_DEG and g.hacc_m == 8.0   # ceil(6.5/2)=4 -> 8 m

def test_no_gnss_hides_position():
    g = decode(encode(Frame(beacon_id=9, seq=1, lat=12.0, lon=80.0, gnss_ok=False)))
    assert g.lat is None and g.lon is None and not g.gnss_ok

def test_crc_rejects_corruption():
    raw = bytearray(encode(Frame(beacon_id=3, seq=5, lat=1.0, lon=2.0, gnss_ok=True)))
    raw[8] ^= 0x01
    assert decode(bytes(raw)) is None

def test_random_vectors_roundtrip():
    rng = random.Random(1)
    for _ in range(1000):
        f = Frame(beacon_id=rng.getrandbits(32), seq=rng.getrandbits(16), utc_s=rng.getrandbits(32), lat=rng.uniform(-80, 80), lon=rng.uniform(-179, 179),
                  hacc_m=rng.uniform(0, 200), gnss_ok=True, train_idx=rng.randrange(16), train_len=rng.randrange(1, 16))
        g = decode(encode(f)); assert g and g.seq == f.seq and abs(g.lat - f.lat) <= LSB_DEG
