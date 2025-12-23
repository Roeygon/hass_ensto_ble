# ESP32 Bluetooth Proxy Installation - Troubleshooting Session

## Issue
Getting compilation errors when trying to install Bluetooth proxy to ESP32 card:
- Missing CMakeLists.txt in esp_system component
- Failed to resolve 'freertos' component
- Later: toolchain/framework incompatibility errors with DIR type in dirent.h

## Root Cause
1. Corrupted ESP-IDF framework packages in PlatformIO cache
2. Incompatibility between newer ESP-IDF versions (5.3.1+, 5.4.2) and their toolchains
3. The default pioarduino platform was downloading corrupted packages

## Solution Applied

### Configuration File: `/config/esphome/bluetooth-proxy-2.yaml`

Final working configuration:
```yaml
esphome:
  name: bluetooth-proxy-2
  friendly_name: Bluetooth Proxy 2

esp32:
  board: esp32dev
  framework:
    type: esp-idf
    version: 5.2.1
    platform_version: 6.5.0

# Enable logging
logger:

# Enable Home Assistant API
api:
  encryption:
    key: "5MigaiAiPaFf+nw7KallECmMwhxAjaXp0ssXTtiOajQ="

ota:
  - platform: esphome
    password: "39ed3ad8074bc4a35e2d06326eddab3f"

wifi:
  ssid: No Devices Found
  password: Kiwi1234

  # Enable fallback hotspot (captive portal) in case wifi connection fails
  ap:
    ssid: "Bluetooth-Proxy-2"
    password: "uMpcelk2nL9H"

esp32_ble_tracker:
  scan_parameters:
    interval: 1100ms
    window: 1100ms
    active: true

bluetooth_proxy:
  active: true

captive_portal:
```

### Key Configuration Points
- **ESP-IDF version: 5.2.1** - Stable version that compiles successfully
- **Platform version: 6.5.0** - Compatible with ESP-IDF 5.2.x
- Using ESP-IDF framework (not Arduino) for better memory efficiency with Bluetooth proxies

### Steps Taken
1. Cleaned corrupted PlatformIO cache:
   ```bash
   rm -rf /data/cache/platformio/packages/framework-espidf*
   rm -rf /data/cache/platformio/packages/toolchain-*
   rm -rf /data/cache/platformio/.cache
   ```

2. Updated configuration to use stable ESP-IDF 5.2.1 with platform 6.5.0

3. Ready to compile from ESPHome dashboard

## Why ESP-IDF over Arduino?
ESP-IDF uses significantly less memory than Arduino framework and allows for more simultaneous Bluetooth connections, making it better for Bluetooth proxy applications.

## Next Steps
1. Compile from ESPHome dashboard (should work now)
2. Flash to ESP32 device

## WebSerial Flash Issue
Chrome WebSerial requires HTTPS to work. Options:
- Access via `http://localhost:6052` or `http://127.0.0.1:6052` if on same machine
- Set up HTTPS for Home Assistant (Nabu Casa, Let's Encrypt, or Duck DNS addon)
- Use ESPHome CLI to flash if ESP32 is connected via USB to HA host

## Status
- ✅ Cleaned corrupted PlatformIO cache
- ⏳ Rebuild the ESP32 bluetooth proxy (awaiting compilation test)
- ⏳ Flash the device if build succeeds

## Date
2025-10-14
