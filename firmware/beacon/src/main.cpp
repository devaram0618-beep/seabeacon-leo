// SeaBeacon-LEO BEACON NODE - HARDENED STARTER (UNTESTED ON HARDWARE; compile with PlatformIO & verify RadioLib APIs)
// Hardware: ESP32 DevKit + Ra-02 (SX1278, 433 MHz) + NEO-6M. Spec: docs/PROTOCOLS.md, docs/HARDWARE.md
#include <Arduino.h>
#include <SPI.h>
#include <RadioLib.h>
#include <TinyGPSPlus.h>
#if defined(ESP32)
#include <esp_task_wdt.h>
#endif
#include "pins.h"
#include "frame.h"

static const double FSTEP_HZ = 32000000.0 / 524288.0;   // SX127x synthesiser step = 61.03515625 Hz
static const double ISM_MIN_HZ = 433050000.0;           // G.S.R. 347(E) permitted band
static const double ISM_MAX_HZ = 434790000.0;
static const uint32_t UTC_EPOCH_2026 = 1767225600UL;    // unix time of 2026-01-01T00:00:00Z
static const uint32_t WDT_TIMEOUT_S = 15;

static SX1278 radio = new Module(PIN_LORA_NSS, PIN_LORA_DIO0, PIN_LORA_RST, PIN_LORA_DIO1);
static TinyGPSPlus gps;
struct Cfg { uint32_t id = 1; double nominal_hz = 433920000.0; int sf = 9; double bw_khz = 125.0; int cr = 5; int pwr_dbm = 8; bool hil = false; uint32_t slot_s = 60; } cfg;
struct Sim { bool on = false; double lat = 0, lon = 0, hacc = 0; uint32_t utc = 0; uint32_t set_ms = 0; } sim;
static bool force_invalid = false;
static uint16_t seq_auto = 0;
static uint32_t last_auto = 0, last_gnss_print = 0;

// ---- safety & time helpers -----------------------------------------------------------------------------------
static bool isValidTxFreq(double hz) { return hz >= ISM_MIN_HZ && hz <= ISM_MAX_HZ; }

// Howard Hinnant civil-date-to-days algorithm (exact UTC, no timezone dependency)
static int64_t daysFromCivil(int y, unsigned m, unsigned d) {
  y -= m <= 2;
  const int era = (y >= 0 ? y : y - 399) / 400;
  const unsigned yoe = static_cast<unsigned>(y - era * 400);
  const unsigned doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
  const unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
  return era * 146097LL + static_cast<int64_t>(doe) - 719468LL;
}

static uint32_t gpsUtcSince2026() {
  if (!gps.date.isValid() || !gps.time.isValid()) return 0;
  int64_t days = daysFromCivil(gps.date.year(), gps.date.month(), gps.date.day());
  int64_t unix_s = days * 86400LL + gps.time.hour() * 3600LL + gps.time.minute() * 60LL + gps.time.second();
  if (unix_s <= (int64_t)UTC_EPOCH_2026) return 0;
  return (uint32_t)(unix_s - (int64_t)UTC_EPOCH_2026);
}

static void wdtInit() {
#if defined(ESP32)
#if defined(ESP_IDF_VERSION_MAJOR) && ESP_IDF_VERSION_MAJOR >= 5
  esp_task_wdt_config_t wcfg = { WDT_TIMEOUT_S * 1000, 0, true };
  esp_task_wdt_init(&wcfg);
#else
  esp_task_wdt_init(WDT_TIMEOUT_S, true);
#endif
  esp_task_wdt_add(NULL);
#endif
}
static void wdtFeed() {
#if defined(ESP32)
  esp_task_wdt_reset();
#endif
}

// ---- radio helpers -------------------------------------------------------------------------------------------
static uint32_t frfFromHz(double hz) { return (uint32_t)llround(hz / FSTEP_HZ); }
static void writeFrf(uint32_t frf) {                          // RegFrf 0x06..0x08; call in STANDBY
  Module* m = radio.getMod();
  m->SPIwriteRegister(0x06, (frf >> 16) & 0xFF);
  m->SPIwriteRegister(0x07, (frf >> 8) & 0xFF);
  m->SPIwriteRegister(0x08, frf & 0xFF);
}
static bool radioInit() {
  if (!isValidTxFreq(cfg.nominal_hz)) {
    Serial.printf("{\"ev\":\"error\",\"where\":\"freq_bounds\",\"freq_hz\":%.1f}\n", cfg.nominal_hz);
    return false;
  }
  SPI.begin(PIN_LORA_SCK, PIN_LORA_MISO, PIN_LORA_MOSI, PIN_LORA_NSS);
  int st = radio.begin(cfg.nominal_hz / 1e6, cfg.bw_khz, cfg.sf, cfg.cr, 0x12, cfg.pwr_dbm, 8, 0);
  if (st != RADIOLIB_ERR_NONE) { Serial.printf("{\"ev\":\"error\",\"where\":\"radio.begin\",\"code\":%d}\n", st); return false; }
  radio.setCRC(true);
  return true;
}

// ---- position source -----------------------------------------------------------------------------------------
static bool getFix(double& lat, double& lon, double& hacc, uint32_t& utc) {
  if (sim.on && !force_invalid) {
    lat = sim.lat; lon = sim.lon; hacc = sim.hacc;
    utc = sim.utc + (millis() - sim.set_ms) / 1000;
    return true;
  }
  if (force_invalid) return false;
  if (gps.location.isValid() && gps.location.age() < 3000 && gps.hdop.isValid()) {
    lat = gps.location.lat(); lon = gps.location.lng(); hacc = gps.hdop.hdop() * 5.0;  // ASSUMPTION: UERE 5 m
    utc = gpsUtcSince2026();
    return true;
  }
  return false;
}

static void sendFrame(uint16_t seq, double shift_hz, uint8_t tidx, uint8_t tlen, bool hil) {
  double target_hz = cfg.nominal_hz + shift_hz;
  if (!isValidTxFreq(target_hz)) {
    Serial.printf("{\"ev\":\"error\",\"where\":\"tx_freq_bounds\",\"freq_hz\":%.1f}\n", target_hz);
    return;
  }
  FrameIn f{}; f.id = cfg.id; f.seq = seq; f.sos = true; f.hil = hil; f.train_idx = tidx; f.train_len = tlen;
  double lat, lon, hacc; uint32_t utc;
  f.gnss_ok = getFix(lat, lon, hacc, utc);
  if (f.gnss_ok) { f.lat = lat; f.lon = lon; f.hacc_m = hacc; f.utc_s = utc; }
  uint8_t buf[FRAME_LEN]; encode_frame(f, buf);
  uint32_t frf = frfFromHz(target_hz);
  radio.standby(); writeFrf(frf);
  uint32_t t0 = micros(); int st = radio.transmit(buf, FRAME_LEN); uint32_t air = (micros() - t0) / 1000;
  double actual = (double)frf * FSTEP_HZ;
  Serial.printf("{\"ev\":\"tx\",\"seq\":%u,\"status\":%d,\"frf\":%lu,\"freq_hz\":%.3f,\"actual_shift_hz\":%.3f,\"airtime_ms\":%lu,\"hil\":%s,\"gnss_ok\":%s}\n",
                seq, st, (unsigned long)frf, actual, actual - cfg.nominal_hz, (unsigned long)air, hil ? "true" : "false", f.gnss_ok ? "true" : "false");
  digitalWrite(PIN_LED, !digitalRead(PIN_LED));
}

static void sendCW(double shift_hz, uint32_t ms) {            // unmodulated carrier for the borrowed RTL-SDR (FSK direct mode)
  double target_hz = cfg.nominal_hz + shift_hz;
  if (!isValidTxFreq(target_hz)) {
    Serial.printf("{\"ev\":\"error\",\"where\":\"cw_freq_bounds\",\"freq_hz\":%.1f}\n", target_hz);
    return;
  }
  if (ms > 60000UL) ms = 60000UL;
  radio.standby();
  int st = radio.beginFSK(cfg.nominal_hz / 1e6, 1.2, 0.6, 50.0, cfg.pwr_dbm, 16, false);
  if (st == RADIOLIB_ERR_NONE) {
    radio.standby(); writeFrf(frfFromHz(target_hz)); radio.transmitDirect();
    uint32_t t0 = millis();
    while (millis() - t0 < ms) { delay(50); wdtFeed(); }
    radio.standby();
  }
  Serial.printf("{\"ev\":\"cw\",\"status\":%d,\"freq_hz\":%.3f,\"ms\":%lu}\n", st, target_hz, (unsigned long)ms);
  radioInit();
}

// ---- serial commands -----------------------------------------------------------------------------------------
static void handleLine(String s) {
  s.trim(); if (!s.length()) return;
  if (s.startsWith("TX,")) {
    long seq; double sh; int ti, tl;
    if (sscanf(s.c_str(), "TX,%ld,%lf,%d,%d", &seq, &sh, &ti, &tl) == 4) sendFrame((uint16_t)seq, sh, ti, tl, true);
    else Serial.println("{\"ev\":\"error\",\"where\":\"TX parse\"}");
  } else if (s.startsWith("CW,")) {
    double sh; long ms;
    if (sscanf(s.c_str(), "CW,%lf,%ld", &sh, &ms) == 2 && ms > 0) sendCW(sh, (uint32_t)ms);
    else Serial.println("{\"ev\":\"error\",\"where\":\"CW parse\"}");
  } else if (s.startsWith("SIM,OFF")) {
    sim.on = false; Serial.println("{\"ev\":\"sim\",\"on\":false}");
  } else if (s.startsWith("SIM,")) {
    double la, lo, ha; unsigned long u;
    if (sscanf(s.c_str(), "SIM,%lu,%lf,%lf,%lf", &u, &la, &lo, &ha) == 4) {
      sim = {true, la, lo, ha, (uint32_t)(u > UTC_EPOCH_2026 ? u - UTC_EPOCH_2026 : 0), millis()};
      Serial.println("{\"ev\":\"sim\",\"on\":true}");
    }
  } else if (s.startsWith("GNSS,FORCE_INVALID,")) {
    force_invalid = s.endsWith("1");
    Serial.printf("{\"ev\":\"gnss_force_invalid\",\"on\":%s}\n", force_invalid ? "true" : "false");
  } else if (s.startsWith("CFG,")) {
    double prev_nom = cfg.nominal_hz;
    int prev_sf = cfg.sf, prev_cr = cfg.cr, prev_pwr = cfg.pwr_dbm;
    int p = 4;
    while (p < (int)s.length()) {
      int c = s.indexOf(',', p); if (c < 0) c = s.length();
      String kv = s.substring(p, c); int e = kv.indexOf('=');
      if (e > 0) {
        String k = kv.substring(0, e), v = kv.substring(e + 1);
        if (k == "sf") cfg.sf = constrain(v.toInt(), 7, 12);
        else if (k == "bw_khz") cfg.bw_khz = v.toFloat();
        else if (k == "cr") cfg.cr = constrain(v.toInt(), 5, 8);
        else if (k == "pwr_dbm") cfg.pwr_dbm = constrain(v.toInt(), 2, 17);
        else if (k == "nominal_hz") cfg.nominal_hz = v.toDouble();
        else if (k == "id") cfg.id = (uint32_t)v.toInt();
        else if (k == "slot_s") cfg.slot_s = max(1L, v.toInt());
        else if (k == "mode") cfg.hil = (v == "hil");
      }
      p = c + 1;
    }
    if (!isValidTxFreq(cfg.nominal_hz)) {
      cfg.nominal_hz = prev_nom; cfg.sf = prev_sf; cfg.cr = prev_cr; cfg.pwr_dbm = prev_pwr;
      Serial.println("{\"ev\":\"cfg\",\"ok\":false,\"error\":\"nominal_hz_out_of_band\"}");
      return;
    }
    bool ok = radioInit();
    Serial.printf("{\"ev\":\"cfg\",\"ok\":%s,\"sf\":%d,\"bw_khz\":%.1f,\"cr\":%d,\"pwr_dbm\":%d,\"nominal_hz\":%.0f,\"mode\":\"%s\"}\n",
                  ok ? "true" : "false", cfg.sf, cfg.bw_khz, cfg.cr, cfg.pwr_dbm, cfg.nominal_hz, cfg.hil ? "hil" : "auto");
  } else if (s == "STATUS") {
    Serial.printf("{\"ev\":\"status\",\"mode\":\"%s\",\"sim\":%s,\"gps_chars\":%lu,\"gps_valid\":%s,\"sats\":%d}\n",
                  cfg.hil ? "hil" : "auto", sim.on ? "true" : "false", (unsigned long)gps.charsProcessed(),
                  gps.location.isValid() ? "true" : "false", gps.satellites.isValid() ? (int)gps.satellites.value() : -1);
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED, OUTPUT);
  pinMode(PIN_SOS_BTN, INPUT_PULLUP);
  Serial2.begin(9600, SERIAL_8N1, PIN_GNSS_RX, PIN_GNSS_TX);
  wdtInit();
  bool ok = radioInit();
  Serial.printf("{\"ev\":\"ready\",\"node\":\"beacon\",\"radio_ok\":%s,\"id\":%lu}\n", ok ? "true" : "false", (unsigned long)cfg.id);
}

void loop() {
  wdtFeed();
  while (Serial2.available()) gps.encode(Serial2.read());
  static String line;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') { handleLine(line); line = ""; }
    else if (c != '\r' && line.length() < 256) line += c;
  }
  if (millis() - last_gnss_print > 1000) {
    last_gnss_print = millis();
    double la, lo, ha; uint32_t u; bool v = getFix(la, lo, ha, u);
    Serial.printf("{\"ev\":\"gnss\",\"valid\":%s,\"lat\":%.6f,\"lon\":%.6f,\"hacc\":%.1f,\"sats\":%d,\"sim\":%s}\n",
                  v ? "true" : "false", v ? la : 0.0, v ? lo : 0.0, v ? ha : 0.0,
                  gps.satellites.isValid() ? (int)gps.satellites.value() : -1, sim.on ? "true" : "false");
  }
  if (!cfg.hil && digitalRead(PIN_SOS_BTN) == LOW && millis() - last_auto > cfg.slot_s * 1000UL) {
    last_auto = millis();
    sendFrame(seq_auto++, 0.0, 0, 1, false);
  }
}
