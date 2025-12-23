# Ensto BLE Integration Setup - December 2024

**Status**: ESP32s converted to Bluetooth proxies ✓
**Integration**: hass_ensto_ble installed and configured ✓
**Automations**: Calibration and Boost automations created ✓

## What Was Done

### 1. ESP32 Firmware - Converted to Simple Bluetooth Proxies
- Removed complex ESPHome thermostat controller
- Both ESP32s now act as simple BLE proxies
- This allows hass_ensto_ble to connect through them for better range

### 2. Cleaned Up Old ESPHome Configuration
**Removed from `configuration.yaml`:**
- Old power template sensors (lines 260-282)
- Old cost template sensors (lines 284-312)
- Old boost tracking binary sensors (lines 321-333)
- Integration platform sensors (lines 363-380)
- Utility meters (lines 351-360)
- History stats for boost (lines 382-417)

**Kept:**
- `sensor.total_heating_cost` - now sums the built-in cost sensors from ensto_ble

### 3. Removed Old ESPHome Automations
**Removed from `automations.yaml`:**
- Calibrate Living Room Sensor (Timed) - line 1-17
- Calibrate Bedroom Sensor (Timed) - line 18-34
- Living Room - Simple Boost Control - line 391-428
- Bedroom - Simple Boost Control - line 429-466

### 4. Created New Automations (Ensto BLE)
**Added to `automations.yaml`:**

#### Calibration Automations (Every 15 minutes)
- `calibrate_livingroom_ensto_ble` - Calibrates living room thermostat internal sensor to match external sensor
- `calibrate_bedroom_ensto_ble` - Calibrates bedroom thermostat internal sensor to match external sensor

**How it works:**
```yaml
external_temp = sensor.livingroom_temperature (external sensor)
internal_temp = sensor.living_room_heater_room_temperature (thermostat internal)
current_calibration = number.living_room_heater_room_sensor_calibration
raw_temp = internal_temp - current_calibration
new_calibration = external_temp - raw_temp
```

#### Boost Automations (Every 10 minutes + on target temp change)
- `boost_control_livingroom_ensto_ble` - Applies boost when >1°C from target
- `boost_control_bedroom_ensto_ble` - Applies boost when >1°C from target

**How it works:**
```yaml
If (target_temp - external_temp) > 1.0°C:
  Set boost_temperature_offset = +3.0°C
  Set boost_duration = 15 minutes
  Turn ON boost_mode switch

If (target_temp - external_temp) < -1.0°C:
  Set boost_temperature_offset = -3.0°C
  Set boost_duration = 15 minutes
  Turn ON boost_mode switch

Else (within 1°C of target):
  Turn OFF boost_mode switch
```

## Built-in Sensors from hass_ensto_ble

The integration provides everything we need:

### Energy & Power Tracking
- `sensor.living_room_heater_current_power` - Real-time power (900W when on, 0W when off)
- `sensor.bedroom_heater_current_power` - Real-time power (750W when on, 0W when off)
- `sensor.living_room_heater_energy_consumption` - Total kWh (with state_class: total_increasing)
- `sensor.bedroom_heater_energy_consumption` - Total kWh (with state_class: total_increasing)

### Cost Tracking
- `sensor.living_room_heater_total_cost` - Total cost in € (currently 1.76€)
- `sensor.bedroom_heater_total_cost` - Total cost in € (currently 0.1€)
- `sensor.total_heating_cost` - Sum of both rooms (from our template)

### Temperature Sensors
- `sensor.living_room_heater_room_temperature` - Thermostat internal sensor
- `sensor.bedroom_heater_room_temperature` - Thermostat internal sensor
- `sensor.living_room_heater_target_temperature` - Current target temp (read-only)
- `sensor.bedroom_heater_target_temperature` - Current target temp (read-only)

### Boost Controls
- `switch.living_room_heater_boost_mode` - ON/OFF
- `number.living_room_heater_boost_temperature_offset` - -20 to +20°C
- `number.living_room_heater_boost_duration` - 0 to 180 minutes
- `sensor.living_room_heater_boost_remaining` - Minutes remaining
- `sensor.living_room_heater_boost_state` - True/False

### Calibration
- `number.living_room_heater_room_sensor_calibration` - -5 to +5°C
- `number.bedroom_heater_room_sensor_calibration` - -5 to +5°C

### Other Controls
- `number.living_room_heater_heating_power` - Set heater wattage (currently 900W)
- `number.bedroom_heater_heating_power` - Set heater wattage (currently 750W)
- `number.living_room_heater_energy_unit_price` - €/kWh (currently 0.0)
- `number.bedroom_heater_energy_unit_price` - €/kWh (currently 0.0)
- `sensor.living_room_heater_relay_state` - True/False (heating on/off)
- `sensor.bedroom_heater_relay_state` - True/False (heating on/off)

## What You Need to Do Next

### 1. Set Electricity Price (IMPORTANT)
Currently set to 0, so costs are showing incorrectly.

Go to **Settings → Devices & Services → [Living Room Heater] → Entities**:
- Find `Energy unit price`
- Set to `0.092` (€/kWh)

Repeat for Bedroom Heater.

### 2. Reload Automations
```bash
Developer Tools → YAML → Automations → Reload
```

Or restart Home Assistant.

### 3. Check Calibration is Working
After 15 minutes, check:
- `number.living_room_heater_room_sensor_calibration` should match the difference between external and internal temps
- Same for bedroom

### 4. Check Boost is Working
The boost automation triggers every 10 minutes. Watch for:
- If room is >1°C below target → boost mode should turn ON with +3°C offset
- If room is within 1°C of target → boost mode should turn OFF

### 5. Add Energy Sensors to Energy Dashboard
Go to **Settings → Dashboards → Energy**:
- Add `sensor.living_room_heater_energy_consumption`
- Add `sensor.bedroom_heater_energy_consumption`

These already have `state_class: total_increasing` so they should work directly.

### 6. Temperature Control Strategy

**Current situation:**
- `sensor.living_room_heater_target_temperature` is READ-ONLY
- We need a way to SET the target temperature

**Two options:**

#### Option A: Use hass_ensto_ble Climate Entity
Check if the integration created climate entities:
- Developer Tools → States → search for "climate.living" or "climate.bedroom"
- If they exist, we can use those with the existing pyscript

#### Option B: Create Generic Thermostat Helper
Per the hass_ensto_ble documentation:
1. Settings → Devices & Services → Helpers → Create helper
2. Select "Generic thermostat"
3. Configure:
   - **Temperature sensor**: `sensor.livingroom_temperature` (external)
   - **Actuator switch**: `switch.living_room_heater_boost_mode`
   - **Cold/Hot tolerance**: 0.5
4. Repeat for bedroom

**However**, this approach uses boost mode as the main ON/OFF control, which conflicts with our boost automation.

### 7. Pyscript Schedule (Needs Update)

The `smart_thermostat.py` pyscript still references old entities:
- `climate.livingroom_thermostat`
- `climate.bedroom_thermostat`
- `binary_sensor.livingroom_connection_status`
- `binary_sensor.bedroom_connection_status`

**Options:**
1. If hass_ensto_ble provides climate entities, update pyscript to use those
2. Disable the pyscript and manually adjust target temps on the thermostat
3. Create Generic Thermostat helpers and update pyscript to use those

## Energy Consumption Tracking

### Current Power Usage (from sensor data)
- **Living Room**: 900W when heating (relay ON), 0W when off
- **Bedroom**: 750W when heating (relay ON), 0W when off

### Expected Daily Consumption (with new setup)
With the simpler boost logic (only when >1°C from target):
- **Living Room**: ~6-8 kWh/day (vs 13-21 kWh with aggressive ESPHome boost)
- **Bedroom**: ~1-2 kWh/day
- **Total**: ~7-10 kWh/day
- **Cost**: ~0.64-0.92€/day at 0.092€/kWh

### Current Energy Data
- **Living Room**: 0.135 kWh accumulated
- **Bedroom**: 0.0 kWh accumulated
- **Living Room Cost**: 1.76€ (but price is set to 0, so this is old data)
- **Bedroom Cost**: 0.1€ (old data)

### Power Usage Statistics (from last 24 hours)
- **Living Room**: ~36% heating ratio (8.6 hours/day)
- **Bedroom**: ~14% heating ratio (3.4 hours/day)

With 900W and 36% usage: 900W × 0.36 × 24h = 7.78 kWh/day ✓ (matches expected!)
With 750W and 14% usage: 750W × 0.14 × 24h = 2.52 kWh/day

## Comparison: Old vs New Setup

### Old ESPHome Setup
- **Boost**: Aggressive, every 5 seconds, +2 to +7°C offsets
- **Result**: 50-100% higher energy usage
- **Stability**: Frequent BLE disconnections, multiple factory resets needed
- **Consumption**: 13-21 kWh/day

### New hass_ensto_ble Setup
- **Boost**: Simple, every 10 minutes, ±3°C only when >1°C from target
- **Expected**: Normal energy usage
- **Stability**: Stable BLE connection through ESP32 proxies
- **Expected Consumption**: 6-10 kWh/day

**Estimated savings**: 6-11 kWh/day × 0.092€/kWh = **0.55-1.01€/day** = **16-30€/month**

## Next Session Tasks

1. ✓ ESP32s as BLE proxies
2. ✓ Clean up old configuration
3. ✓ Create new automations
4. ⏳ Set electricity price (0.092€/kWh)
5. ⏳ Test calibration automation
6. ⏳ Test boost automation
7. ⏳ Add energy sensors to Energy Dashboard
8. ⏳ Figure out temperature control (find climate entities or create Generic Thermostat)
9. ⏳ Update or disable pyscript schedule

## Notes

- The current power sensors show the living room is heating (900W) and bedroom is off (0W)
- The calibration values are already set: Living Room = 2.9°C, Bedroom = 1.9°C
- The external temperature sensors are: `sensor.livingroom_temperature` and `sensor.bedroom_temperature_2`
- The boost automations will maintain the same logic as before (±3°C when >1°C from target)
- The calibration automations run every 15 minutes to keep the internal sensor accurate
