# Smart Thermostat Connection Status Fix - Session Notes
**Date**: October 19, 2025
**Session**: Added connection status checks to prevent automation from running when thermostats are offline

---

## Problem Statement

The smart thermostat automation would continue running even when the thermostat devices were disconnected/offline, leading to:
- Unnecessary service calls to disconnected devices
- Error spam in logs
- Wasted automation cycles

---

## Solution Implemented

### 1. **Added Connection Status Checks in Pyscript**

Added a helper function to check if devices are connected:

```python
def _is_device_connected(room: str) -> bool:
    """Check if the thermostat device is connected."""
    try:
        status = state.get(f"binary_sensor.{room}_connection_status")
        return status == "on"
    except Exception:
        log.warning(f"{room}: Unable to check connection status")
        return False
```

Updated `_control_room()` to skip control for disconnected devices:

```python
def _control_room(room: str):
    try:
        # Check if device is connected
        if not _is_device_connected(room):
            log.warning(f"{room}: Device not connected, skipping control")
            return

        # Get target temperature based on schedule
        target_temp = _get_target_temperature(room)

        # Set the thermostat setpoint - ESPHome handles boost automatically
        service.call("climate", "set_temperature", entity_id=f"climate.{room}_thermostat", temperature=target_temp)
        log.info(f"{room}: Set target temperature to {target_temp}°C (ESPHome handles boost)")
```

**Sensors Used**:
- `binary_sensor.bedroom_connection_status` - Bedroom thermostat online/offline
- `binary_sensor.livingroom_connection_status` - Living room thermostat online/offline

---

### 2. **Updated Automation Conditions**

Modified `/config/automations.yaml` to add connection status checks:

**Before**:
```yaml
- id: smart_thermostat_periodic_control
  alias: Smart Thermostat - Periodic Control
  triggers:
  - trigger: time_pattern
    minutes: /5
  - trigger: homeassistant
    event: start
  - trigger: state
    entity_id:
    - input_number.livingroom_desired_temp
    - input_number.bedroom_desired_temp
    - input_number.workday_temp_reduction
  conditions: []  # No conditions!
  actions:
  - service: pyscript.smart_thermostat_control
    data:
      room: all
  mode: restart
```

**After**:
```yaml
- id: smart_thermostat_periodic_control
  alias: Smart Thermostat - Periodic Control
  description: Run smart thermostat control every 5 minutes (only when devices are connected)
  triggers:
  - trigger: time_pattern
    minutes: /5
  - trigger: homeassistant
    event: start
  - trigger: state
    entity_id:
    - input_number.livingroom_desired_temp
    - input_number.bedroom_desired_temp
    - input_number.workday_temp_reduction
  - trigger: state  # NEW: Trigger when devices reconnect
    entity_id:
    - binary_sensor.bedroom_connection_status
    - binary_sensor.livingroom_connection_status
    to: 'on'
  conditions:  # NEW: Only run if at least one device connected
  - condition: or
    conditions:
    - condition: state
      entity_id: binary_sensor.bedroom_connection_status
      state: 'on'
    - condition: state
      entity_id: binary_sensor.livingroom_connection_status
      state: 'on'
  actions:
  - service: pyscript.smart_thermostat_control
    data:
      room: all
  mode: restart
```

**Key Changes**:
1. Added trigger when devices reconnect (state changes to 'on')
2. Added OR condition: automation only runs if at least one thermostat is connected
3. Individual room checks in pyscript skip disconnected rooms

---

## How Boost Offset Works

### ESPHome Automatic Boost

The ESPHome integration **automatically handles boost offset** when you set a target temperature via `climate.set_temperature`.

**How it works** (`/config/esphome-ensto/config/esphome-ensto.yaml:707-774`):

1. **Runs every 2 minutes** when target temperature changes
2. **Calculates boost offset** based on:
   - Difference between external sensor and device's internal sensor
   - Current temperature calibration value
   - Distance from target temperature
3. **Applies smart overcompensation**:
   - Far below target (>0.5°C): Add +2°C boost to heat faster
   - Far above target (>0.5°C): Add -5°C boost to turn off heating
   - Close to target: Gentle control (diff * 1.5)
4. **Writes boost to thermostat** via Bluetooth

**Example**:
```
External sensor: 20°C
Target set by pyscript: 22°C
ESPHome calculates:
  - Base needed boost: 22 - 20 = 2°C
  - Distance from target: 2°C (far below)
  - Final boost offset: 2 + 2 (overcompensation) = 4°C
  - Duration: 15 minutes (hardcoded)

Device sees effective target: 22°C + 4°C = 26°C
Device heats until external sensor reads 22°C
Result: Stops at 22°C without overshoot ✓
```

### Why ESPHome Automatic Boost is Better

1. **Runs more frequently** - Every 2 minutes vs pyscript's 5 minutes
2. **Already implemented and tested** - No need to reinvent the wheel
3. **Sophisticated logic** - Handles external sensors, calibration, and overcompensation
4. **No conflicts** - Single source of truth for boost control
5. **No recompilation needed** - Already working in your ESPHome firmware

---

## Files Modified

### 1. `/config/pyscript/smart_thermostat.py`
**Changed**:
- Added `_is_device_connected()` function
- Updated `_control_room()` to check connection before control
- Removed manual boost calculation (ESPHome handles it)

**What pyscript does**:
- Calculates scheduled target temperature (weekday/weekend, vacation mode, etc.)
- Sets target via `climate.set_temperature`
- ESPHome automatically handles boost offset

### 2. `/config/automations.yaml`
**Changed**:
- Added connection status trigger (when devices reconnect)
- Added OR condition (runs if ANY device is connected)
- Updated description

### 3. `/config/esphome-ensto/config/esphome-ensto.yaml`
**No changes needed** - Automatic boost already working

---

## Benefits

### 1. **Automation Stops When Devices Offline**
- No unnecessary service calls to disconnected devices
- No error spam in logs
- Cleaner operation

### 2. **Individual Room Independence**
- If bedroom offline, living room continues working
- OR condition allows partial operation
- Per-room connection checks in pyscript

### 3. **Automatic Recovery**
- Automation triggers when devices reconnect
- Resumes control immediately
- No manual intervention needed

### 4. **ESPHome Handles Boost Automatically**
- Sophisticated boost calculation
- Considers external sensors, calibration, distance from target
- No conflict between manual and automatic boost
- No ESPHome recompilation needed

---

## Testing & Validation

### Expected Log Output

**When device connected**:
```
smart_thermostat: Smart thermostat control triggered for: all
smart_thermostat: bedroom: Work hours, reduced to 21.0°C (floor: 21°C)
smart_thermostat: bedroom: Set target temperature to 21.0°C (ESPHome handles boost)
smart_thermostat: livingroom: Set target temperature to 22.5°C (ESPHome handles boost)
smart_thermostat: Smart thermostat control completed
```

**When device disconnected**:
```
smart_thermostat: Smart thermostat control triggered for: all
smart_thermostat: bedroom: Device not connected, skipping control
smart_thermostat: livingroom: Set target temperature to 22.5°C (ESPHome handles boost)
smart_thermostat: Smart thermostat control completed
```

**When both devices disconnected**:
```
(Automation doesn't run at all due to OR condition)
```

**When device reconnects**:
```
(Automation triggers immediately)
smart_thermostat: Smart thermostat control triggered for: all
smart_thermostat: bedroom: Set target temperature to 21.5°C (ESPHome handles boost)
smart_thermostat: livingroom: Set target temperature to 22.5°C (ESPHome handles boost)
smart_thermostat: Smart thermostat control completed
```

### How to Monitor

**Check connection status**:
```
Developer Tools → States → Search for:
- binary_sensor.bedroom_connection_status
- binary_sensor.livingroom_connection_status
```

**Check boost is being applied**:
```
Developer Tools → States → Search for:
- sensor.bedroom_temperature_boost_offset (should update every 2 min)
- sensor.bedroom_temperature_boost_minutes_left (should count down from 15)
- sensor.livingroom_temperature_boost_offset
- sensor.livingroom_temperature_boost_minutes_left
```

**Check ESPHome logs** (from ESPHome dashboard):
```
Look for: "New climate boost offset set to X.XX°C for 15 minutes"
This confirms ESPHome automatic boost is working
```

---

## Troubleshooting

### Issue: Automation not running

**Check**:
1. Are both devices showing as disconnected?
2. Is the automation enabled? (Developer Tools → Automations)
3. Check automation conditions in UI

### Issue: Boost offset not updating

**Check**:
1. Is ESPHome automatic boost enabled? (Should be - no changes needed)
2. Check ESPHome logs for "New climate boost offset set to..."
3. Verify external temperature sensors are working: `sensor.{room}_temperature`
4. Check calibration automations are running (every 15 minutes)

### Issue: Temperature still overshooting

**Check**:
1. Is boost offset sensor updating? Check `sensor.{room}_temperature_boost_offset`
2. Look at ESPHome logs to see calculated boost values
3. External temperature sensor might be inaccurate
4. Calibration might need adjustment

### Issue: Device shows connected but control failing

**Check**:
1. ESPHome device status in Settings → Devices & Services → ESPHome
2. Climate entity available: `climate.{room}_thermostat`
3. Check pyscript logs for specific errors

---

## Related Entities

### Sensors Read by Pyscript
- `binary_sensor.bedroom_connection_status` - Device online/offline
- `binary_sensor.livingroom_connection_status` - Device online/offline
- `input_number.bedroom_desired_temp` - User's desired temperature
- `input_number.livingroom_desired_temp` - User's desired temperature
- `input_number.workday_temp_reduction` - Temperature reduction amount
- `input_boolean.input_boolean_sleep_focus_mode` - Vacation mode

### Sensors Updated by ESPHome (for monitoring)
- `sensor.bedroom_room_temperature` - Current room temp (calibrated)
- `sensor.bedroom_temperature_boost_offset` - Current boost offset
- `sensor.bedroom_temperature_boost_minutes_left` - Boost time remaining
- `sensor.livingroom_room_temperature` - Current room temp (calibrated)
- `sensor.livingroom_temperature_boost_offset` - Current boost offset
- `sensor.livingroom_temperature_boost_minutes_left` - Boost time remaining

### Services Called
- `climate.set_temperature` - Sets target temperature (triggers ESPHome auto-boost)

### Automations
- `smart_thermostat_periodic_control` - Main automation (updated with connection checks)
- `Calibrate Living Room Sensor (Timed)` - Runs every 15 min (existing)
- `Calibrate Bedroom Sensor (Timed)` - Runs every 15 min (existing)

---

## Summary

The fix adds connection status awareness to the smart thermostat automation:
- **Automation level**: OR condition prevents running when both devices offline
- **Pyscript level**: Individual room checks skip disconnected devices
- **Auto-recovery**: Triggers when devices reconnect

**Boost offset** is handled automatically by ESPHome and works perfectly - no changes needed there!

---

**End of Session Notes**
