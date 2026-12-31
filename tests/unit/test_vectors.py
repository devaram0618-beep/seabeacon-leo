import json
import pathlib

from seabeacon.rf.frame import FRAME_LEN, LSB_DEG, Frame, decode, encode


def test_vectors_match_encoder_and_roundtrip_all_1000():
    p = pathlib.Path(__file__).resolve().parents[2] / "firmware" / "tools" / "vectors.json"
    vectors = json.loads(p.read_text(encoding="utf-8"))
    assert len(vectors) == 1000
    for v in vectors:
        f = Frame(**v["in"])
        encoded = encode(f)
        assert len(encoded) == FRAME_LEN
        assert encoded.hex() == v["hex"]

        decoded = decode(bytes.fromhex(v["hex"]))
        assert decoded is not None
        assert decoded.beacon_id == f.beacon_id
        assert decoded.seq == f.seq
        assert decoded.utc_s == f.utc_s
        assert decoded.sos == f.sos
        assert decoded.gnss_ok == f.gnss_ok
        assert decoded.low_batt == f.low_batt
        assert decoded.acked == f.acked
        assert decoded.hil == f.hil
        assert decoded.train_idx == f.train_idx
        assert decoded.train_len == f.train_len
        if f.gnss_ok:
            assert decoded.lat is not None and abs(decoded.lat - f.lat) <= LSB_DEG
            assert decoded.lon is not None and abs(decoded.lon - f.lon) <= LSB_DEG
        else:
            assert decoded.lat is None
            assert decoded.lon is None
            assert decoded.hacc_m is None

        # Re-encoding the decoded frame must produce byte-for-byte identical output
        reencoded = encode(decoded)
        assert reencoded.hex() == v["hex"]
