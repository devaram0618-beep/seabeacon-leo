#pragma once
// ESP32 DevKit (30-pin) pin map shared by beacon and receiver (see docs/HARDWARE.md)
#define PIN_LORA_SCK   18
#define PIN_LORA_MISO  19
#define PIN_LORA_MOSI  23
#define PIN_LORA_NSS    5   // strapping pin: do not pull low at boot
#define PIN_LORA_RST   14
#define PIN_LORA_DIO0  26   // TxDone/RxDone
#define PIN_LORA_DIO1  27
// beacon only
#define PIN_GNSS_RX    16   // ESP32 RX2  <- NEO-6M TX
#define PIN_GNSS_TX    17   // ESP32 TX2  -> NEO-6M RX
#define PIN_SOS_BTN    32   // button to GND, INPUT_PULLUP
#define PIN_LED        13
