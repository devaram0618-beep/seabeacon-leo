"""Generate firmware/tools/vectors.json: frames + expected bytes, used by host tests of firmware/beacon/src/frame.h and by Python tests."""
import json, random, sys
sys.path.insert(0, "../../src")
from seabeacon.rf.frame import Frame, encode
rng = random.Random(42); out = []
for i in range(1000):
    f = Frame(beacon_id=rng.getrandbits(32), seq=rng.getrandbits(16), utc_s=rng.getrandbits(32), lat=rng.uniform(-80, 80), lon=rng.uniform(-179, 179),
              hacc_m=rng.uniform(0, 200), gnss_ok=bool(i % 3), hil=bool(i % 2), train_idx=rng.randrange(16), train_len=rng.randrange(1, 16))
    out.append({"in": f.__dict__, "hex": encode(f).hex()})
json.dump(out, open("vectors.json", "w"))
print(len(out), "vectors written")
