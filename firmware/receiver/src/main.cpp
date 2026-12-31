// SeaBeacon-LEO RECEIVER NODE - HARDENED STARTER (UNTESTED ON HARDWARE; compile with PlatformIO & verify RadioLib APIs)
// ESP32 + Ra-02, USB serial to the laptop. Reports every packet as one JSON line.
#include <Arduino.h>
#include <SPI.h>
#include <RadioLib.h>
#if defined(ESP32)
#include <esp_task_wdt.h>
#endif

#define PIN_LORA_SCK 18
#define PIN_LORA_MISO 19
#define PIN_LORA_MOSI 23
#define PIN_LORA_NSS 5
#define PIN_LORA_RST 14
#define PIN_LORA_DIO0 26
#define PIN_LORA_DIO1 27

static const double ISM_MIN_HZ = 433050000.0;
static const double ISM_MAX_HZ = 434790000.0;
static const uint32_t WDT_TIMEOUT_S = 15;

static SX1278 radio = new Module(PIN_LORA_NSS, PIN_LORA_DIO0, PIN_LORA_RST, PIN_LORA_DIO1);
struct Cfg { double nominal_hz = 433920000.0; int sf = 9; double bw_khz = 125.0; int cr = 5; int pwr_dbm = 2; } cfg;
static volatile bool rx_flag = false;
static void IRAM_ATTR onRx() { rx_flag = true; }

static bool isValidFreq(double hz) { return hz >= ISM_MIN_HZ && hz <= ISM_MAX_HZ; }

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

static bool radioInit() {
  if (!isValidFreq(cfg.nominal_hz)) {
    Serial.printf("{\"ev\":\"error\",\"where\":\"freq_bounds\",\"freq_hz\":%.1f}\n", cfg.nominal_hz);
    return false;
  }
  SPI.begin(PIN_LORA_SCK, PIN_LORA_MISO, PIN_LORA_MOSI, PIN_LORA_NSS);
  int st = radio.begin(cfg.nominal_hz / 1e6, cfg.bw_khz, cfg.sf, cfg.cr, 0x12, cfg.pwr_dbm, 8, 0);
  if (st != RADIOLIB_ERR_NONE) { Serial.printf("{\"ev\":\"error\",\"where\":\"radio.begin\",\"code\":%d}\n", st); return false; }
  radio.setCRC(true);
  radio.setDio0Action(onRx, RISING);
  st = radio.startReceive();
  return st == RADIOLIB_ERR_NONE;
}

static void handleLine(String s) {
  s.trim();
  if (s.startsWith("CFG,")) {
    double prev_nom = cfg.nominal_hz;
    int p = 4;
    while (p < (int)s.length()) {
      int c = s.indexOf(',', p); if (c < 0) c = s.length();
      String kv = s.substring(p, c); int e = kv.indexOf('=');
      if (e > 0) {
        String k = kv.substring(0, e), v = kv.substring(e + 1);
        if (k == "sf") cfg.sf = constrain(v.toInt(), 7, 12);
        else if (k == "bw_khz") cfg.bw_khz = v.toFloat();
        else if (k == "cr") cfg.cr = constrain(v.toInt(), 5, 8);
        else if (k == "nominal_hz") cfg.nominal_hz = v.toDouble();
        else if (k == "pwr_dbm") cfg.pwr_dbm = constrain(v.toInt(), 2, 17);
      }
      p = c + 1;
    }
    if (!isValidFreq(cfg.nominal_hz)) {
      cfg.nominal_hz = prev_nom;
      Serial.println("{\"ev\":\"cfg\",\"ok\":false,\"error\":\"nominal_hz_out_of_band\"}");
      return;
    }
    bool ok = radioInit();
    Serial.printf("{\"ev\":\"cfg\",\"ok\":%s,\"sf\":%d,\"bw_khz\":%.1f,\"nominal_hz\":%.0f}\n",
                  ok ? "true" : "false", cfg.sf, cfg.bw_khz, cfg.nominal_hz);
  } else if (s == "SYNC") {
    Serial.printf("{\"ev\":\"sync\",\"t_ms\":%lu,\"t_us\":%lu}\n", (unsigned long)millis(), (unsigned long)micros());
  } else if (s.startsWith("TXACK,")) {
    /* OPTIONAL Tier-4: build ACK frame (docs/PROTOCOLS.md) and radio.transmit(); then radioInit() to return to RX */
    Serial.println("{\"ev\":\"txack\",\"status\":\"not_implemented\"}");
  }
}

void setup() {
  Serial.begin(115200);
  wdtInit();
  bool ok = radioInit();
  Serial.printf("{\"ev\":\"ready\",\"node\":\"receiver\",\"radio_ok\":%s}\n", ok ? "true" : "false");
}

void loop() {
  wdtFeed();
  static String line;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') { handleLine(line); line = ""; }
    else if (c != '\r' && line.length() < 256) line += c;
  }
  if (rx_flag) {
    rx_flag = false;
    uint8_t buf[64];
    size_t len = radio.getPacketLength();
    if (len > sizeof(buf)) len = sizeof(buf);
    uint32_t t_ms = millis(), t_us = micros();
    int st = radio.readData(buf, len);
    float fei = radio.getFrequencyError();       // VERIFY units/sign against bench T1 before trusting
    float rssi = radio.getRSSI();
    float snr = radio.getSNR();
    if (st == RADIOLIB_ERR_NONE) {
      Serial.printf("{\"ev\":\"rx\",\"t_ms\":%lu,\"t_us\":%lu,\"rssi\":%.1f,\"snr\":%.2f,\"fei_hz\":%.3f,\"len\":%u,\"hex\":\"",
                    (unsigned long)t_ms, (unsigned long)t_us, rssi, snr, fei, (unsigned)len);
      for (size_t i = 0; i < len; i++) Serial.printf("%02x", buf[i]);
      Serial.println("\"}");
    } else {
      Serial.printf("{\"ev\":\"rx_err\",\"t_ms\":%lu,\"code\":%d,\"rssi\":%.1f,\"snr\":%.2f,\"fei_hz\":%.3f}\n",
                    (unsigned long)t_ms, st, rssi, snr, fei);
    }
    radio.startReceive();
  }
}
