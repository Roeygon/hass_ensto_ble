# ESPHome Service Registration Fix - October 18, 2025

## Problem Discovered
ESPHome services were not being registered in Home Assistant, causing automation errors:
- `esphome.bluetooth_proxy_set_bedroom_thermostat_temperature_calibration` - **NOT FOUND**
- `esphome.bluetooth_proxy_2_set_livingroom_thermostat_temperature_calibration` - **NOT FOUND**

**Error in logs:**
```
ERROR [homeassistant.components.automation.calibrate_living_room_sensor_timed]
Service not found for call_service at pos 2: Action esphome.bluetooth_proxy_2_set_livingroom_thermostat_temperature_calibration not found
```

## Root Cause
The `api:` section in device YAML files was **overriding** the base config's `api:` section, which contained the service definitions. When you override a top-level key in YAML, it completely replaces it rather than merging.

## Solution Applied

### 1. Fixed Device Names (Shortened)
**Changed from:** `bluetooth-proxy` / `bluetooth-proxy-2`
**Changed to:** `bedroom` / `livingroom`

### 2. Fixed API Configuration Structure
- Removed default substitutions from `/config/esphome-ensto/config/esphome-ensto.yaml` (lines 1-8)
- Removed empty `api:` section from base config (kept only in device files)
- Added service definitions to device-specific YAML files with encryption keys

### 3. Added Temporary WiFi Configuration
To allow OTA upload with new hostname:
```yaml
wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
  use_address: 192.168.50.69  # or .90 for livingroom
```

## Files Modified

### `/config/esphome/secrets.yaml`
```yaml
# API encryption keys
bedroom_api_key: "YogQIBXIrpyIUEtlwj/Qzm8UyjOzknp7MaoiVczdm2k="
livingroom_api_key: "5MigaiAiPaFf+nw7KallECmMwhxAjaXp0ssXTtiOajQ="
```

### `/config/esphome/bluetooth-proxy.yaml`
- Changed `name: bedroom` (was `bluetooth-proxy`)
- Added full `api:` section with encryption key and all 4 services
- Added temporary `wifi.use_address: 192.168.50.69`

### `/config/esphome/bluetooth-proxy-2.yaml`
- Changed `name: livingroom` (was `bluetooth-proxy-2`)
- Added full `api:` section with encryption key and all 4 services
- Added temporary `wifi.use_address: 192.168.50.90`

### `/config/esphome-ensto/config/esphome-ensto.yaml`
- Removed default substitutions (lines 1-8)
- Removed `api:` section (now defined per-device)
- Added comment documenting required substitutions

### `/config/automations.yaml`
Updated all thermostat automations to use new entity names:

**Old entities → New entities:**
- `climate.bluetooth_proxy_bedroom_thermostat` → `climate.bedroom_thermostat`
- `climate.bluetooth_proxy_2_living_room_thermostat` → `climate.livingroom_thermostat`
- `sensor.bluetooth_proxy_bedroom_room_temperature` → `sensor.bedroom_room_temperature`
- `sensor.bluetooth_proxy_2_living_room_room_temperature` → `sensor.livingroom_room_temperature`
- `binary_sensor.bluetooth_proxy_bedroom_boost_status` → `binary_sensor.bedroom_boost_status`
- `binary_sensor.bluetooth_proxy_2_living_room_boost_status` → `binary_sensor.livingroom_boost_status`

**Old services → New services:**
- `esphome.bluetooth_proxy_set_bedroom_thermostat_temperature_calibration` → `esphome.bedroom_set_bedroom_thermostat_temperature_calibration`
- `esphome.bluetooth_proxy_2_set_livingroom_thermostat_temperature_calibration` → `esphome.livingroom_set_livingroom_thermostat_temperature_calibration`
- `esphome.bluetooth_proxy_set_bedroom_thermostat_temperature_boost_offset` → `esphome.bedroom_set_bedroom_thermostat_temperature_boost_offset`
- `esphome.bluetooth_proxy_2_set_livingroom_thermostat_temperature_boost_offset` → `esphome.livingroom_set_livingroom_thermostat_temperature_boost_offset`

### `/config/scripts.yaml`
Updated sensor references:
- `sensor.bluetooth_proxy_bedroom_room_temperature` → `sensor.bedroom_room_temperature`
- `sensor.bluetooth_proxy_bedroom_target_temperature` → `sensor.bedroom_target_temperature`
- `sensor.bluetooth_proxy_2_living_room_room_temperature` → `sensor.livingroom_room_temperature`
- `sensor.bluetooth_proxy_2_living_room_target_temperature` → `sensor.livingroom_target_temperature`

Updated service calls to match new names.

## Device IP Addresses
- **Bedroom** (bluetooth-proxy): `192.168.50.69`
- **Living Room** (bluetooth-proxy-2): `192.168.50.90`

## Next Steps (PENDING)

### 1. ✅ COMPLETED - Upload Firmware to ESP32 Devices
Via ESPHome Dashboard → Install → Wirelessly:
- ✅ Uploaded `bedroom.yaml` (connected to 192.168.50.69)
- ✅ Uploaded `livingroom.yaml` (connected to 192.168.50.90)

### 2. After Restart - Remove Temporary WiFi Config
Once devices are running with new names, remove these lines from both YAML files:
```yaml
# Temporary: Use IP address for upload since hostname changed
wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
  use_address: 192.168.50.XX
```

Devices will then be accessible as:
- `bedroom.local`
- `livingroom.local`

### 3. After Restart - Verify Services Are Registered
Check Developer Tools → Services for:
- `esphome.bedroom_set_bedroom_thermostat_temperature_calibration`
- `esphome.bedroom_set_bedroom_thermostat_temperature_boost_offset`
- `esphome.bedroom_set_bedroom_thermostat_max_power`
- `esphome.bedroom_set_bedroom_thermostat_kwh_price`
- `esphome.livingroom_set_livingroom_thermostat_temperature_calibration`
- `esphome.livingroom_set_livingroom_thermostat_temperature_boost_offset`
- `esphome.livingroom_set_livingroom_thermostat_max_power`
- `esphome.livingroom_set_livingroom_thermostat_kwh_price`

### 4. After Restart - Test Calibration Automations
The automations will run every 15 minutes and should no longer show errors:
- **Calibrate Bedroom Sensor (Timed)**
- **Calibrate Living Room Sensor (Timed)**

### 5. After Services Verified - Update Dashboards (Optional)
All dashboard entity references should be updated to use shorter names:
- `climate.bedroom_thermostat`
- `climate.livingroom_thermostat`
- `sensor.bedroom_*`
- `sensor.livingroom_*`
- etc.

## Calibration Automation Explained

### Purpose
Automatically calibrates the Ensto thermostats' internal sensors to match external room temperature sensors every 15 minutes.

### How It Works
1. Reads external sensor: `sensor.bedroom_temperature` or `sensor.livingroom_temperature`
2. Reads thermostat's internal sensor: `sensor.bedroom_room_temperature` or `sensor.livingroom_room_temperature`
3. Calculates offset: `external_temp - internal_temp`
4. Calls ESPHome service to set calibration offset on the thermostat

### Example
- External sensor: **21.5°C**
- Internal sensor: **20.0°C**
- Calculated offset: **1.5°C**
- Result: Thermostat adds 1.5°C to all internal readings

This ensures the thermostat uses the more accurate external room sensor for heating decisions.

## Benefits of New Entity Names

### Before (Too Long)
- `climate.bluetooth_proxy_2_living_room_thermostat`
- `sensor.bluetooth_proxy_2_living_room_room_temperature`
- `esphome.bluetooth_proxy_2_set_livingroom_thermostat_temperature_calibration`

### After (Cleaner)
- `climate.livingroom_thermostat`
- `sensor.livingroom_room_temperature`
- `esphome.livingroom_set_livingroom_thermostat_temperature_calibration`

Much easier to read and work with!

## Technical Notes

### ESPHome Service Definition Format
Services are defined in the `api:` section:
```yaml
api:
  encryption:
    key: !secret bedroom_api_key
  services:
    - service: set_${devicename}_temperature_calibration
      variables:
        temperature_offset: float
      then:
        - ble_client.ble_write:
            # BLE write logic here
```

Service name in Home Assistant: `esphome.{device_name}_set_{devicename}_temperature_calibration`

Where:
- `{device_name}` = substitution `name` (e.g., "bedroom")
- `{devicename}` = substitution `devicename` (e.g., "bedroom_thermostat")

### Why `use_address` is Needed
When ESPHome device name changes:
1. Old hostname: `bluetooth-proxy.local`
2. New hostname: `bedroom.local`
3. Device still advertises as `bluetooth-proxy.local` until reflashed
4. ESPHome tries to upload to `bedroom.local` → **fails**
5. Solution: `use_address: 192.168.50.69` tells ESPHome to use IP directly
6. After first upload with new firmware, device advertises as `bedroom.local`
7. Remove `use_address` line for future uploads

## Pairing Data Preservation
Factory reset IDs are stored in ESP32 flash with `restore_value: yes`, so they survive firmware updates. **No re-pairing needed** after OTA upload.

## Status
- [x] ESPHome YAML configurations fixed
- [x] Automations updated with new entity names
- [x] Scripts updated with new entity names
- [x] **COMPLETED: Firmware uploaded to ESP32 devices**
- [x] **COMPLETED: Services are registered and working**
- [x] **COMPLETED: Temporary WiFi config removed**
- [x] **COMPLETED: Dashboards updated**
