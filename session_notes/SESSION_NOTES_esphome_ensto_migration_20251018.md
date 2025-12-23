# ESPHome-Ensto Integration Migration - October 18, 2025

## Summary
Migrated from `hass_ensto_ble` custom integration to ESPHome-based `esphome-ensto` integration for 2 Ensto Bluetooth thermostats.

## Devices
- **Bedroom (EPHE5-BT)**: MAC `0c:43:14:44:01:fb` → `bluetooth-proxy` (ESP32)
- **Living Room (ELTE6-BT)**: MAC `34:25:b4:6e:38:8c` → `bluetooth-proxy-2` (ESP32)

## Changes Made

### 1. ESPHome Configuration
**Repository cloned**: `/config/esphome-ensto/` from https://github.com/jumakki/esphome-ensto

**Files Modified:**
- `/config/esphome/secrets.yaml` - Added thermostat MAC addresses
- `/config/esphome/bluetooth-proxy.yaml` - Replaced with Bedroom thermostat config
- `/config/esphome/bluetooth-proxy-2.yaml` - Replaced with Living Room thermostat config

**Backups Created:**
- `/config/esphome/archive/bluetooth-proxy-backup-20251018.yaml`
- `/config/esphome/archive/bluetooth-proxy-2-backup-20251018.yaml`

### 2. Entity Name Mappings

#### Bedroom Thermostat
| Old Entity | New Entity |
|------------|------------|
| `climate.bedroom_climate_controller` | `climate.bluetooth_proxy_bedroom_thermostat` |
| `sensor.heater_bedroom_room_temperature` | `sensor.bluetooth_proxy_bedroom_room_temperature` |
| `sensor.heater_bedroom_target_temperature` | `sensor.bluetooth_proxy_bedroom_target_temperature` |
| `switch.heater_bedroom_boost_mode` | `binary_sensor.bluetooth_proxy_bedroom_boost_status` |
| `number.heater_bedroom_room_sensor_calibration` | Service: `esphome.bluetooth_proxy_set_bedroom_thermostat_temperature_calibration` |
| `number.heater_bedroom_boost_duration` | Service parameter in boost offset service |
| `sensor.heater_bedroom_power_usage` | `sensor.bluetooth_proxy_bedroom_power_consumption_current_hour_kwh` |

#### Living Room Thermostat
| Old Entity | New Entity |
|------------|------------|
| `climate.living_room_climate_controller` | `climate.bluetooth_proxy_2_living_room_thermostat` |
| `sensor.heater_living_room_room_temperature` | `sensor.bluetooth_proxy_2_living_room_room_temperature` |
| `sensor.heater_living_room_target_temperature` | `sensor.bluetooth_proxy_2_living_room_target_temperature` |
| `switch.heater_living_room_boost_mode` | `binary_sensor.bluetooth_proxy_2_living_room_boost_status` |
| `number.heater_living_room_room_sensor_calibration` | Service: `esphome.bluetooth_proxy_2_set_livingroom_thermostat_temperature_calibration` |
| `number.heater_living_room_boost_duration` | Service parameter in boost offset service |
| `sensor.heater_living_room_power_usage` | `sensor.bluetooth_proxy_2_living_room_power_consumption_current_hour_kwh` |

### 3. Automations Updated (`/config/automations.yaml`)
- **Living Room - Control Boost on Heat Mode** - Updated climate entity
- **Turn Off Living Room Boost When Target Reached** - Updated to use boost service instead of switch
- **Calibrate Living Room Sensor (Timed)** - Updated to use ESPHome calibration service
- **Bedroom - Control Boost on Heat Mode** - Updated climate entity
- **Turn Off Bedroom Boost When Target Reached** - Updated to use boost service instead of switch
- **Calibrate Bedroom Sensor (Timed)** - Updated to use ESPHome calibration service

### 4. Scripts Updated (`/config/scripts.yaml`)
- **set_living_room_boost_based_on_temp** - Updated to use `esphome.bluetooth_proxy_2_set_livingroom_thermostat_temperature_boost_offset` service
- **set_bedroom_boost_based_on_temp** - Updated to use `esphome.bluetooth_proxy_set_bedroom_thermostat_temperature_boost_offset` service

### 5. Configuration Changes (`/config/configuration.yaml`)
- Removed `climate:` platform for `generic_thermostat` (Living Room & Bedroom)
- ESPHome integration now provides climate entities directly

### 6. Dashboard Updates
**Files Modified:**
- `/config/.storage/lovelace.dashboard_new` - Updated 2 thermostat cards + sensor chips
- `/config/.storage/lovelace.conditional_test` - Updated 2 thermostat cards

### 7. Integration Removal
- Removed integration entries via UI:
  - `EPHE5-BT Bedroom` (entry_id: `01JT61M6MJBHT5M1NRAYWDV3SN`)
  - `ELTE6-BT Living room` (entry_id: `01K7SGVF5XQSZ66GQBP18BWATC`)
- Deleted `/config/custom_components/hass_ensto_ble/` directory
- Deleted `/config/.storage/ensto_ble_devices` (cleaned by HA)

### 8. Cleanup
**Deleted:**
- `/config/session_notes/SESSION_NOTES_ensto_heater_bluetooth_connection_fix.md`
- `/config/session_notes/SESSION_NOTES_ensto_heater_entity_fix.md`
- Unused `ensto1_mac` from secrets.yaml

## New ESPHome Services Available

### Bedroom Thermostat
- `esphome.bluetooth_proxy_set_bedroom_thermostat_temperature_boost_offset`
  - Parameters: `boost_offset` (-20.00 to 20.00 °C), `length_minutes` (0-300)
- `esphome.bluetooth_proxy_set_bedroom_thermostat_temperature_calibration`
  - Parameters: `temperature_offset` (-5.0 to 5.0 °C)
- `esphome.bluetooth_proxy_set_bedroom_thermostat_max_power`
  - Parameters: `max_power` (watts)
- `esphome.bluetooth_proxy_set_bedroom_thermostat_kwh_price`
  - Parameters: `energy_unit_id` (1=€, 2=SEK, 3=NOK, 4=RUB, 5=$), `price_per_kwh`

### Living Room Thermostat
- `esphome.bluetooth_proxy_2_set_livingroom_thermostat_temperature_boost_offset`
- `esphome.bluetooth_proxy_2_set_livingroom_thermostat_temperature_calibration`
- `esphome.bluetooth_proxy_2_set_livingroom_thermostat_max_power`
- `esphome.bluetooth_proxy_2_set_livingroom_thermostat_kwh_price`

## Rollback Instructions

If you need to revert to the old integration:

### 1. Restore ESPHome Configs
```bash
cp /config/esphome/archive/bluetooth-proxy-backup-20251018.yaml /config/esphome/bluetooth-proxy.yaml
cp /config/esphome/archive/bluetooth-proxy-2-backup-20251018.yaml /config/esphome/bluetooth-proxy-2.yaml
```

### 2. Reinstall Old Integration
```bash
# Restore custom component (need to find backup or re-clone from source)
# git clone https://github.com/ExMacro/hass_ensto_ble /config/custom_components/hass_ensto_ble
```

### 3. Restore Configuration Files

**configuration.yaml** - Uncomment/restore:
```yaml
climate:
  - platform: generic_thermostat
    name: Living Room Climate Controller
    heater: switch.heater_living_room_boost_mode
    target_sensor: sensor.heater_living_room_room_temperature
    min_temp: 15
    max_temp: 25
    ac_mode: false
    target_temp: 21
    cold_tolerance: 0.3
    hot_tolerance: 0.3
    min_cycle_duration:
      seconds: 300
    keep_alive:
      minutes: 5

  - platform: generic_thermostat
    name: Bedroom Climate Controller
    heater: switch.heater_bedroom_boost_mode
    target_sensor: sensor.heater_bedroom_room_temperature
    min_temp: 15
    max_temp: 25
    ac_mode: false
    target_temp: 21
    cold_tolerance: 0.3
    hot_tolerance: 0.3
    min_cycle_duration:
      seconds: 300
    keep_alive:
      minutes: 5
```

### 4. Revert Automations & Scripts
Use git/backup to restore previous versions of:
- `/config/automations.yaml`
- `/config/scripts.yaml`

Or manually replace:
- Climate entities back to `climate.living_room_climate_controller` and `climate.bedroom_climate_controller`
- Sensor entities back to `sensor.heater_*` format
- Services back to `switch.turn_on/off` and `number.set_value`

### 5. Revert Dashboards
Restore from backup or manually change entities back in:
- `/config/.storage/lovelace.dashboard_new`
- `/config/.storage/lovelace.conditional_test`

### 6. Add Integration via UI
- Settings → Devices & Services → Add Integration
- Search for "Ensto BLE"
- Add both thermostats by MAC address

### 7. Restart Home Assistant
```bash
ha core restart
```

## Notes
- Factory reset IDs from old integration stored in `/config/.storage/ensto_ble_devices` (deleted):
  - Bedroom: `4150997048`
  - Living Room: `2873273737`
- ESPHome handles pairing automatically once thermostats are in pairing mode
- External temperature sensors remain: `sensor.bedroom_temperature` and `sensor.livingroom_temperature`
- ESPHome integration provides more features: power monitoring, electricity pricing, detailed sensors

## Verification Checklist
- [x] Both thermostats connected and paired
- [x] Automations updated and tested
- [x] Scripts updated and tested
- [x] Dashboards showing correct entities
- [x] Old integration files removed
- [x] Configuration cleaned up

## Post-Migration
- Set max heating power via services (if not already set)
- Configure electricity pricing for cost tracking
- Monitor boost automation behavior
- Verify temperature calibration automations working correctly
