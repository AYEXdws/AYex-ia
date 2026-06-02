# ESP32 PlatformIO Usage

## Firmware path

- `esp32-client/platformio.ini`
- `esp32-client/src/main.cpp`
- `esp32-client/include/device_config.h`
- `esp32-client/include/device_config.local.h` (local only, ignored by git)

## 1) Configure device constants

Do not put Wi-Fi secrets, local IP addresses, or machine-specific paths in
`esp32-client/include/device_config.h`.

Create a local override file at `esp32-client/include/device_config.local.h`:

```cpp
#pragma once

#define DEVICE_CONFIG_WIFI_SSID "your-wifi-ssid"
#define DEVICE_CONFIG_WIFI_PASS "your-wifi-password"
#define DEVICE_CONFIG_AYEX_VOICE_HOST "192.168.1.10"
#define DEVICE_CONFIG_AYEX_VOICE_PORT 8000
#define DEVICE_CONFIG_AYEX_VOICE_PATH "/voice/turn"
#define DEVICE_CONFIG_AYEX_WORKSPACE "/absolute/local/path/to/ayex-ia"
#define DEVICE_CONFIG_AYEX_VOICE_NAME "alloy"
```

The local file is ignored by git. `esp32-client/include/device_config.h` keeps
safe defaults and the shared audio/pin constants.

Local override values map to these runtime constants:

- `WIFI_SSID`
- `WIFI_PASS`
- `AYEX_VOICE_HOST`
- `AYEX_VOICE_PORT`
- `AYEX_VOICE_PATH` (default `/voice/turn` for compatibility)
- `AYEX_WORKSPACE`
- `AYEX_VOICE_NAME`

## 2) Build

```bash
cd esp32-client
pio run
```

## 3) Upload

```bash
pio run -t upload
```

## 4) Serial monitor

```bash
pio device monitor
```

## Notes

- Framework: Arduino
- Board: `esp32-s3-devkitc-1`
- Audio stack: INMP441 via I2S RX, MAX98357 via I2S TX
- No external Arduino libraries are required beyond core ESP32 Arduino framework
