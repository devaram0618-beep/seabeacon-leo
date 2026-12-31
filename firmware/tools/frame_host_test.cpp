// Host unit test checking C++ encode_frame() (firmware/beacon/src/frame.h) against firmware/tools/vectors.json.
// Compile & run:
//   g++ -std=c++17 -O2 -I firmware/beacon/src firmware/tools/frame_host_test.cpp -o /tmp/frame_host_test
//   /tmp/frame_host_test firmware/tools/vectors.json
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include "frame.h"

static bool get_raw_val(const std::string& obj, const std::string& key, std::string& out) {
  std::string pat = "\"" + key + "\":";
  size_t pos = obj.find(pat);
  if (pos == std::string::npos) return false;
  pos += pat.size();
  while (pos < obj.size() && obj[pos] == ' ') pos++;
  if (pos < obj.size() && obj[pos] == '"') {
    size_t end = obj.find('"', pos + 1);
    out = obj.substr(pos + 1, end - pos - 1);
    return true;
  }
  size_t end = obj.find_first_of(",}", pos);
  out = obj.substr(pos, end - pos);
  return true;
}

static bool get_bool(const std::string& obj, const std::string& key) {
  std::string v;
  return get_raw_val(obj, key, v) && v.find("true") != std::string::npos;
}

static double get_double(const std::string& obj, const std::string& key) {
  std::string v;
  if (!get_raw_val(obj, key, v) || v == "null") return 0.0;
  return std::stod(v);
}

static unsigned long long get_u64(const std::string& obj, const std::string& key) {
  std::string v;
  if (!get_raw_val(obj, key, v) || v == "null") return 0ULL;
  return std::stoull(v);
}

int main(int argc, char** argv) {
  const char* path = (argc > 1) ? argv[1] : "firmware/tools/vectors.json";
  std::ifstream ifs(path);
  if (!ifs) {
    std::cerr << "Cannot open " << path << "\n";
    return 2;
  }
  std::stringstream ss;
  ss << ifs.rdbuf();
  std::string data = ss.str();

  size_t pos = 0;
  size_t total = 0;
  size_t mismatches = 0;
  while (true) {
    size_t in_pos = data.find("\"in\":", pos);
    if (in_pos == std::string::npos) break;
    size_t brace_start = data.find('{', in_pos);
    size_t brace_end = data.find('}', brace_start);
    std::string in_obj = data.substr(brace_start, brace_end - brace_start + 1);
    size_t hex_pos = data.find("\"hex\":", brace_end);
    size_t entry_end = data.find('}', hex_pos);
    std::string hex_obj = data.substr(hex_pos, entry_end - hex_pos + 1);
    std::string expected_hex;
    get_raw_val(hex_obj, "hex", expected_hex);

    FrameIn f{};
    f.id = static_cast<uint32_t>(get_u64(in_obj, "beacon_id"));
    f.seq = static_cast<uint16_t>(get_u64(in_obj, "seq"));
    f.utc_s = static_cast<uint32_t>(get_u64(in_obj, "utc_s"));
    f.lat = get_double(in_obj, "lat");
    f.lon = get_double(in_obj, "lon");
    f.hacc_m = get_double(in_obj, "hacc_m");
    f.sos = get_bool(in_obj, "sos");
    f.gnss_ok = get_bool(in_obj, "gnss_ok");
    f.low_batt = get_bool(in_obj, "low_batt");
    f.acked = get_bool(in_obj, "acked");
    f.hil = get_bool(in_obj, "hil");
    f.train_idx = static_cast<uint8_t>(get_u64(in_obj, "train_idx"));
    f.train_len = static_cast<uint8_t>(get_u64(in_obj, "train_len"));

    uint8_t out[FRAME_LEN];
    encode_frame(f, out);
    char hex_buf[FRAME_LEN * 2 + 1];
    for (size_t i = 0; i < FRAME_LEN; i++) std::snprintf(hex_buf + i * 2, 3, "%02x", out[i]);
    hex_buf[FRAME_LEN * 2] = '\0';

    if (expected_hex != hex_buf) {
      std::cerr << "MISMATCH vector " << total << ": expected " << expected_hex << " got " << hex_buf << "\n";
      mismatches++;
    }
    total++;
    pos = entry_end + 1;
  }

  std::cout << "Checked " << total << " vectors, mismatches=" << mismatches << "\n";
  return (total > 0 && mismatches == 0) ? 0 : 1;
}
