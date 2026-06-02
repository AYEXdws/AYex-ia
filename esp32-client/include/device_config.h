#pragma once

#include <Arduino.h>

#if defined(__has_include) && __has_include("device_config.local.h")
#include "device_config.local.h"
#endif

#ifndef DEVICE_CONFIG_WIFI_SSID
#define DEVICE_CONFIG_WIFI_SSID "CHANGE_ME_WIFI_SSID"
#endif

#ifndef DEVICE_CONFIG_WIFI_PASS
#define DEVICE_CONFIG_WIFI_PASS "CHANGE_ME_WIFI_PASSWORD"
#endif

#ifndef DEVICE_CONFIG_AYEX_VOICE_HOST
#define DEVICE_CONFIG_AYEX_VOICE_HOST "CHANGE_ME_BACKEND_HOST"
#endif

#ifndef DEVICE_CONFIG_AYEX_VOICE_PORT
#define DEVICE_CONFIG_AYEX_VOICE_PORT 8000
#endif

#ifndef DEVICE_CONFIG_AYEX_VOICE_PATH
#define DEVICE_CONFIG_AYEX_VOICE_PATH "/voice/turn"
#endif

#ifndef DEVICE_CONFIG_AYEX_WORKSPACE
#define DEVICE_CONFIG_AYEX_WORKSPACE ""
#endif

#ifndef DEVICE_CONFIG_AYEX_VOICE_NAME
#define DEVICE_CONFIG_AYEX_VOICE_NAME "alloy"
#endif

namespace device_config {

// Override local values in ignored `device_config.local.h` before uploading.
inline constexpr const char* WIFI_SSID = DEVICE_CONFIG_WIFI_SSID;
inline constexpr const char* WIFI_PASS = DEVICE_CONFIG_WIFI_PASS;
inline constexpr const char* AYEX_VOICE_HOST = DEVICE_CONFIG_AYEX_VOICE_HOST;
inline constexpr uint16_t AYEX_VOICE_PORT = DEVICE_CONFIG_AYEX_VOICE_PORT;
inline constexpr const char* AYEX_VOICE_PATH = DEVICE_CONFIG_AYEX_VOICE_PATH;  // Backward-compatible endpoint alias.
inline constexpr const char* AYEX_WORKSPACE = DEVICE_CONFIG_AYEX_WORKSPACE;
inline constexpr const char* AYEX_VOICE_NAME = DEVICE_CONFIG_AYEX_VOICE_NAME;

inline constexpr uint32_t SAMPLE_RATE = 24000;
inline constexpr uint32_t HTTP_TIMEOUT_MS = 180000;
inline constexpr uint32_t MAX_RECORD_MS = 2500;
inline constexpr uint32_t SILENCE_MS = 550;
inline constexpr uint32_t MIN_SPEECH_MS = 350;
inline constexpr uint32_t TURN_COOLDOWN_MS = 450;
inline constexpr float SPK_GAIN = 1.8f;
inline constexpr int MIC_START_THRESHOLD = 920;
inline constexpr int MIC_CONTINUE_THRESHOLD = 620;
inline constexpr size_t PRE_ROLL_FRAMES = 6;  // ~60ms
inline constexpr size_t MAX_PCM_BYTES = (SAMPLE_RATE * 2 * MAX_RECORD_MS) / 1000;

// INMP441
inline constexpr int MIC_BCLK_PIN = 4;
inline constexpr int MIC_WS_PIN = 5;
inline constexpr int MIC_SD_PIN = 6;

// MAX98357A
inline constexpr int SPK_BCLK_PIN = 17;
inline constexpr int SPK_WS_PIN = 18;
inline constexpr int SPK_DIN_PIN = 16;

}  // namespace device_config
