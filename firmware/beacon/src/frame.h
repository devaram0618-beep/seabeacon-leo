#pragma once
// C++ port of src/seabeacon/rf/frame.py. Must produce byte-identical frames (tools/crc_vectors.py -> firmware/tools/vectors.json).
#include <stdint.h>
#include <math.h>
static const uint8_t FRAME_VERSION = 1;
static const size_t PAYLOAD_LEN = 20, FRAME_LEN = 22;
static const double LSB_DEG = 360.0 / 16777216.0;

inline uint16_t crc16_ccitt_false(const uint8_t* d, size_t n, uint16_t crc = 0xFFFF) {
  for (size_t i = 0; i < n; i++) { crc ^= (uint16_t)d[i] << 8;
    for (int b = 0; b < 8; b++) crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1); }
  return crc;
}
struct FrameIn { uint32_t id; uint16_t seq; uint32_t utc_s; double lat, lon, hacc_m; bool sos, gnss_ok, low_batt, acked, hil; uint8_t train_idx, train_len; };
inline void put24(uint8_t* p, int32_t v) { p[0] = (v >> 16) & 0xFF; p[1] = (v >> 8) & 0xFF; p[2] = v & 0xFF; }
inline void encode_frame(const FrameIn& f, uint8_t out[FRAME_LEN]) {
  out[0] = (f.sos << 7) | (f.gnss_ok << 6) | (f.low_batt << 5) | (f.acked << 4) | (f.hil << 3) | FRAME_VERSION;
  out[1] = f.id >> 24; out[2] = f.id >> 16; out[3] = f.id >> 8; out[4] = f.id;
  out[5] = f.seq >> 8; out[6] = f.seq;
  out[7] = f.utc_s >> 24; out[8] = f.utc_s >> 16; out[9] = f.utc_s >> 8; out[10] = f.utc_s;
  put24(out + 11, (int32_t)lround((f.gnss_ok ? f.lat : 0.0) / LSB_DEG));
  put24(out + 14, (int32_t)lround((f.gnss_ok ? f.lon : 0.0) / LSB_DEG));
  int hc = f.gnss_ok ? (int)ceil(f.hacc_m / 2.0) : 0; if (hc > 127) hc = 127;
  uint16_t status = (uint16_t)(hc << 9); out[17] = status >> 8; out[18] = status & 0xFF;
  out[19] = (uint8_t)(((f.train_idx & 0xF) << 4) | (f.train_len & 0xF));
  uint16_t crc = crc16_ccitt_false(out, PAYLOAD_LEN); out[20] = crc >> 8; out[21] = crc & 0xFF;
}
