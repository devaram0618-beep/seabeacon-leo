# Firmware tools
- `crc_vectors.py` writes `vectors.json` (1,000 frames with expected bytes) from the Python encoder.
- Host check of the C++ encoder (no hardware needed): generate a small C++ test that includes `firmware/beacon/src/frame.h`, encodes the vectors and compares hex. It was run once during preparation with 300 vectors and gave 0 mismatches; recreate it as `firmware/tools/frame_host_test.cpp` and add it to the Makefile.
- The firmware in `beacon/` and `receiver/` is an UNTESTED starter written without hardware: compile it with PlatformIO, fix any RadioLib API differences, and report them.
