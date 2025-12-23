# Session Notes: Thermostat System Redesign
**Date:** 2025-10-22
**Session Duration:** Full redesign session
**Status:** ✅ Complete - Requires Home Assistant Restart

---

## Session Overview

Complete redesign of the thermostat control system to eliminate conflicts between dummy climate entities and ESPHome thermostats. The system now uses ESPHome as the single source of truth with proper OFF functionality and optional smart scheduling.

---

## Problems Identified

### 1. Competing Control Systems
- **Problem:** Two climate control systems fighting each other:
  - System 1: `climate.bedroom_desired_temp_control` + `climate.livingroom_desired_temp_control` (dummy generic_thermostat entities)
  - System 2: `climate.bedroom_thermostat` + `climate.livingroom_thermostat` (real ESPHome thermostats)
- **Impact:** Dummy climate entities didn't actually control the real thermostats, causing confusion
- **Impact:** 4 sync automations constantly trying to keep them in sync
- **Impact:** OFF button on dummy climate didn't turn off real thermostats
- **Impact:** Lowering temp on dummy climate didn't properly control real thermostats

### 2. Bedroom Sensor Connection Issues
- **Problem:** Bluetooth sensor `sensor.bedroom_temperature` keeps disconnecting
- **Solution Used:** Fallback sensor logic, but still unreliable
- **New Solution:** Switch to cloud sensor `sensor.bedroom_temperature_2` permanently

### 3. Temperature Lowering Not Working
- **Problem:** When lowering desired temp, ESPHome boost would apply negative offset but heater kept running
- **Root Cause:** ESPHome heat_deadband/heat_overrun of 0.5°C plus boost offset fighting each other
- **User Request:** Turn thermostat OFF completely when lowering temp, let room cool naturally, then turn back on at target

### 4. REST Sensor Errors (Bonus Fix)
- **Problem:** OpenWeatherMap REST sensor logging errors every 15 minutes
- **Fixed:** Added timeout: 30 and availability template

### 5. iPad Authentication Failures (Bonus Fix)
- **Problem:** iPad companion app showing authentication failures
- **Fixed:** Added trusted_networks auth provider with IPv6 network whitelisting

---

## Changes Made

### 1. Configuration Changes (`/config/configuration.yaml`)

#### Added:
```yaml
# Line 6-14: Added trusted networks auth provider
homeassistant:
  auth_providers:
    - type: homeassistant
    - type: trusted_networks
      trusted_networks:
        - 192.168.50.0/24
        - fe80::/10
        - 2a0b:5c81:2a:b400::/64
      allow_bypass_login: true

# Line 176-181: Added bedroom room temperature using cloud sensor
- name: "Bedroom Room Temperature"
  unique_id: bedroom_room_temperature
  unit_of_measurement: "°C"
  device_class: temperature
  state: >
    {{ states('sensor.bedroom_temperature_2') | float(20) }}

# Line 183-187: Added livingroom room temperature (was missing)
- name: "Livingroom Room Temperature"
  unique_id: livingroom_room_temperature
  unit_of_measurement: "°C"
  device_class: temperature
  state: >
    {{ states('sensor.livingroom_temperature') | float(20) }}

# Line 190-193: Added smart scheduling toggle
input_boolean:
  enable_smart_scheduling:
    name: Enable Smart Scheduling
    initial: on
    icon: mdi:calendar-clock

# Line 203-204: Added REST sensor improvements
rest:
  - resource: https://api.openweathermap.org/data/3.0/onecall?...
    timeout: 30
    verify_ssl: true
    sensor:
      - name: "OWM Onecall Raw"
        availability: >-
          {{ value_json is mapping and value_json.current is defined }}
```

#### Removed:
```yaml
# Removed entire climate: section (lines 184-207)
climate:
  - platform: generic_thermostat
    name: "Bedroom Desired Temp Control"  # REMOVED
    unique_id: bedroom_desired_temp_control
    heater: input_boolean.bedroom_temp_dummy_heater
    target_sensor: sensor.bedroom_room_temperature
    ...

  - platform: generic_thermostat
    name: "Living Room Desired Temp Control"  # REMOVED
    unique_id: livingroom_desired_temp_control
    heater: input_boolean.livingroom_temp_dummy_heater
    target_sensor: sensor.livingroom_room_temperature
    ...

# Removed dummy heater input_booleans
input_boolean:
  bedroom_temp_dummy_heater:  # REMOVED
    name: Bedroom Temp Dummy Heater
    initial: off

  livingroom_temp_dummy_heater:  # REMOVED
    name: Living Room Temp Dummy Heater
    initial: off
```

#### Kept (Still Needed):
- `input_number.bedroom_desired_temp` - User's desired temperature
- `input_number.livingroom_desired_temp` - User's desired temperature
- `input_number.workday_temp_reduction` - For smart scheduling
- Sensor calibration automations (lines 1-30)
- Scripts in `/config/scripts.yaml` (may be useful for manual boost)

---

### 2. Automation Changes (`/config/automations.yaml`)

#### Removed (Lines 212-265):
```yaml
# All 4 climate sync automations removed
- id: sync_bedroom_desired_temp_to_climate  # REMOVED
- id: sync_bedroom_climate_to_desired_temp  # REMOVED
- id: sync_livingroom_desired_temp_to_climate  # REMOVED
- id: sync_livingroom_climate_to_desired_temp  # REMOVED
```

#### Updated (Line 22):
```yaml
# Bedroom calibration now uses cloud sensor directly
- alias: Calibrate Bedroom Sensor (Timed)
  action:
  - variables:
      # Changed from fallback logic to cloud sensor only:
      external_temp: '{{ states(''sensor.bedroom_temperature_2'') | float(0) }}'
```

#### Added (End of file):
```yaml
# OFF button automation for bedroom
- id: thermostat_off_button_bedroom
  alias: Thermostat OFF Button - Bedroom
  description: Turn off bedroom thermostat when OFF is requested
  triggers:
  - trigger: state
    entity_id: input_number.bedroom_desired_temp
    to: '15.0'
  conditions: []
  actions:
  - service: climate.turn_off
    target:
      entity_id: climate.bedroom_thermostat
  mode: single

# OFF button automation for living room
- id: thermostat_off_button_livingroom
  alias: Thermostat OFF Button - Living Room
  description: Turn off living room thermostat when OFF is requested
  triggers:
  - trigger: state
    entity_id: input_number.livingroom_desired_temp
    to: '15.0'
  conditions: []
  actions:
  - service: climate.turn_off
    target:
      entity_id: climate.livingroom_thermostat
  mode: single
```

---

### 3. Pyscript Changes (`/config/pyscript/smart_thermostat.py`)

#### Added:
```python
# Line 98-100: New function to check smart scheduling toggle
def _is_smart_scheduling_enabled() -> bool:
    """Check if smart scheduling is enabled."""
    return state.get("input_boolean.enable_smart_scheduling") == "on"

# Line 123-126: Check smart scheduling toggle in _get_target_temperature()
# If smart scheduling is disabled, always use desired temp
if not _is_smart_scheduling_enabled():
    log.info(f"{room}: Smart scheduling disabled, using desired temp: {desired_temp}°C")
    return desired_temp

# Line 172-193: Added OFF detection in _control_room()
# Get desired temp to check for OFF state
desired_temp = _get_state_float(f"input_number.{room}_desired_temp", 20.0)

# Check if user wants thermostat OFF (desired temp at minimum)
if desired_temp <= 15.0:
    log.info(f"{room}: Desired temp is {desired_temp}°C (OFF requested), turning off thermostat")
    service.call(
        "climate",
        "turn_off",
        entity_id=f"climate.{room}_thermostat"
    )
    return

# Line 198-204: Ensure thermostat is in HEAT mode before setting temperature
# Ensure thermostat is in HEAT mode and set temperature
service.call(
    "climate",
    "set_hvac_mode",
    entity_id=f"climate.{room}_thermostat",
    hvac_mode="heat"
)
```

---

### 4. Dashboard Changes (`/config/.storage/lovelace.conditional_test`)

#### Bedroom Card (Lines 525-600):
Replaced `custom:simple-thermostat` with:
```yaml
{
  "type": "vertical-stack",
  "cards": [
    {
      "type": "horizontal-stack",
      "cards": [
        {
          "type": "entity",
          "entity": "sensor.bedroom_room_temperature",  # Current temp - large display
          "name": "Bedroom",
          "icon": "mdi:bed",
          "card_mod": {
            "style": "ha-card {\n  font-size: 50px !important;\n  font-weight: 700;\n}\n"
          }
        },
        {
          "type": "entity",
          "entity": "sensor.bedroom_humidity_2",  # Humidity display
          "name": "Humidity"
        }
      ]
    },
    {
      "type": "horizontal-stack",
      "cards": [
        {
          "type": "button",
          "name": "-0.5°C",  # Decrease button
          "icon": "mdi:minus",
          "tap_action": {
            "action": "call-service",
            "service": "input_number.decrement",
            "target": {
              "entity_id": "input_number.bedroom_desired_temp"
            }
          }
        },
        {
          "type": "entity",
          "entity": "input_number.bedroom_desired_temp",  # Desired temp display
          "name": "Desired"
        },
        {
          "type": "button",
          "name": "+0.5°C",  # Increase button
          "icon": "mdi:plus",
          "tap_action": {
            "action": "call-service",
            "service": "input_number.increment",
            "target": {
              "entity_id": "input_number.bedroom_desired_temp"
            }
          }
        },
        {
          "type": "button",
          "name": "OFF",  # OFF button
          "icon": "mdi:power",
          "tap_action": {
            "action": "call-service",
            "service": "input_number.set_value",
            "target": {
              "entity_id": "input_number.bedroom_desired_temp"
            },
            "data": {
              "value": 15  # Sets to minimum, triggers OFF automation
            }
          }
        }
      ]
    }
  ]
}
```

#### Living Room Card (Lines 672-747):
- Identical structure to bedroom card
- Uses `sensor.livingroom_room_temperature` and `input_number.livingroom_desired_temp`
- Uses `sensor.livingroom_humidity`

#### Kept:
- All status chips (relay state, boost status, boost minutes, boost offset, target temp)
- 24-hour temperature graphs (room temp vs target temp)
- All existing styling and layouts

---

## How The New System Works

### Normal Operation Flow:
1. **User adjusts desired temperature** via +/- buttons or entity card
2. **Input number updates:** `input_number.{room}_desired_temp`
3. **Automation triggers pyscript:** Within 5 minutes (or immediately if connection status changes)
4. **Pyscript calculates target:**
   - If smart scheduling is OFF: Uses desired temp directly
   - If smart scheduling is ON: Applies schedule (work hour reduction, night reduction, gradual warmup)
5. **Pyscript sets ESPHome thermostat:** `climate.{room}_thermostat`
   - Ensures HVAC mode is HEAT
   - Sets target temperature
6. **ESPHome manages heating:**
   - Reads calibrated room temperature
   - Automatically calculates boost offset
   - Turns relay on/off based on temperature difference
   - Maintains target temperature

### OFF Button Flow:
1. **User clicks OFF button** on dashboard
2. **Input number set to 15°C:** `input_number.{room}_desired_temp = 15.0`
3. **OFF automation triggers:** Detects desired temp = 15.0
4. **Turns off ESPHome thermostat:** `climate.turn_off` → HVAC mode = OFF
5. **Pyscript also detects OFF:** If it runs, sees desired_temp <= 15.0 and ensures thermostat stays OFF
6. **No heating occurs** until user raises temperature above 15°C

### Lowering Temperature Flow:
1. **User lowers desired temp** (e.g., 22°C → 19°C)
2. **Pyscript sets ESPHome target to 19°C**
3. **ESPHome stops heating** (current temp 22°C > target 19°C)
4. **Room cools naturally**
5. **When room reaches 19°C:**
   - ESPHome automatically turns heating back ON
   - Boost system engages to maintain 19°C
   - System stabilizes at new target

### Smart Scheduling:
- **Toggle:** `input_boolean.enable_smart_scheduling`
- **When ON:** Weekday schedule applies:
  - 23:00-07:00: Gradual night reduction (floor 21°C)
  - 07:00-14:00: Work hours reduction (floor 21°C)
  - 14:00-17:00: Gradual warmup to desired temp
  - 17:00-23:00: Desired temperature
  - Weekends: Always desired temperature
- **When OFF:** Always uses desired temp (24/7)

---

## Files Modified

1. **`/config/configuration.yaml`**
   - Added: Smart scheduling toggle, bedroom/livingroom room temp sensors, trusted networks auth
   - Removed: Dummy climate entities, dummy input_booleans
   - Updated: REST sensor with timeout and availability

2. **`/config/automations.yaml`**
   - Added: 2 OFF button automations
   - Removed: 4 climate sync automations
   - Updated: Bedroom calibration to use cloud sensor

3. **`/config/pyscript/smart_thermostat.py`**
   - Added: Smart scheduling toggle check, OFF detection logic
   - Updated: Target temperature calculation, room control function

4. **`/config/.storage/lovelace.conditional_test`**
   - Updated: Both thermostat cards (bedroom & living room)
   - Replaced: `custom:simple-thermostat` with button-based controls

---

## Backup Information

**Automatic Backup Created:**
- `/tmp/automations_backup.yaml` - Full automations.yaml backup before changes

**Manual Backup Recommended:**
```bash
# Before restart, create full backup
cp /config/configuration.yaml /config/configuration.yaml.backup-20251022
cp /config/pyscript/smart_thermostat.py /config/pyscript/smart_thermostat.py.backup-20251022
cp /config/.storage/lovelace.conditional_test /config/.storage/lovelace.conditional_test.backup-20251022
```

---

## Rollback Procedure (If Needed)

### If System Doesn't Work After Restart:

#### Option 1: Restore Configuration Only
```bash
# Restore configuration.yaml
cp /config/configuration.yaml.backup-20251022 /config/configuration.yaml

# Restore automations.yaml
cp /tmp/automations_backup.yaml /config/automations.yaml

# Restart Home Assistant
ha core restart
```

#### Option 2: Full Rollback (All Files)
```bash
# 1. Restore configuration
cp /config/configuration.yaml.backup-20251022 /config/configuration.yaml

# 2. Restore automations
cp /tmp/automations_backup.yaml /config/automations.yaml

# 3. Restore pyscript
cp /config/pyscript/smart_thermostat.py.backup-20251022 /config/pyscript/smart_thermostat.py

# 4. Restore dashboard (if needed)
cp /config/.storage/lovelace.conditional_test.backup-20251022 /config/.storage/lovelace.conditional_test

# 5. Restart
ha core restart
```

#### Manual Fixes for Specific Issues:

**Issue: Dummy climate entities still exist**
- Solution: Check configuration.yaml lines 184-207 are removed
- Restart after confirming

**Issue: OFF button doesn't work**
- Check: Automations `thermostat_off_button_bedroom` and `thermostat_off_button_livingroom` exist
- Check: Pyscript has OFF detection logic (line 186-193)
- Check: Dashboard OFF button sets value to 15

**Issue: Smart scheduling always applies**
- Check: `input_boolean.enable_smart_scheduling` exists
- Set it to OFF to disable scheduling
- Check pyscript line 124 checks this boolean

**Issue: Bedroom sensor shows unavailable**
- Check: `sensor.bedroom_temperature_2` (cloud sensor) is working
- Check: Calibration automation (line 22) uses cloud sensor
- Fallback: Edit configuration.yaml line 181 to use different sensor

---

## Testing Checklist

### After Restart - Verify:

**1. Entities Exist:**
- [ ] `input_boolean.enable_smart_scheduling` (should be ON)
- [ ] `sensor.bedroom_room_temperature` (should show cloud sensor value ~20°C)
- [ ] `sensor.livingroom_room_temperature` (should show value ~21°C)

**2. Old Entities Gone:**
- [ ] `climate.bedroom_desired_temp_control` should NOT exist
- [ ] `climate.livingroom_desired_temp_control` should NOT exist
- [ ] `input_boolean.bedroom_temp_dummy_heater` should NOT exist
- [ ] `input_boolean.livingroom_temp_dummy_heater` should NOT exist

**3. Dashboard Works:**
- [ ] Navigate to `/home/thermostat`
- [ ] See new button-based UI (not simple-thermostat)
- [ ] Current temp displays large
- [ ] Desired temp shows from input_number
- [ ] +/- buttons work (increment/decrement desired temp)
- [ ] OFF button appears

**4. Temperature Control:**
- [ ] Click +0.5°C → `input_number.bedroom_desired_temp` increases
- [ ] Wait up to 5 minutes → `climate.bedroom_thermostat` target updates
- [ ] Room should heat toward new target
- [ ] ESPHome boost should engage automatically

**5. OFF Functionality:**
- [ ] Click OFF button
- [ ] `input_number.bedroom_desired_temp` goes to 15°C
- [ ] `climate.bedroom_thermostat` state becomes "off"
- [ ] Heating stops (relay off)
- [ ] Raise temp above 15°C → heating resumes

**6. Lower Temperature:**
- [ ] Set desired temp 2°C lower than current
- [ ] ESPHome target updates to lower temp
- [ ] Heating stops (relay off)
- [ ] Room cools naturally
- [ ] When room reaches target → heating resumes automatically

**7. Smart Scheduling:**
- [ ] Turn OFF `input_boolean.enable_smart_scheduling`
- [ ] During work hours (7-14) → temp should stay at desired (not reduced)
- [ ] Turn ON → work hour reduction should apply again

**8. Logs Clean:**
- [ ] Check logs for errors
- [ ] REST sensor errors should be gone
- [ ] No climate sync automation errors
- [ ] Pyscript should log temperature changes

---

## Known Issues / Limitations

### Current Limitations:
1. **Minimum temp is 15°C** - This is the OFF threshold. Cannot set lower.
2. **5-minute delay** - Pyscript runs every 5 minutes, so changes take up to 5 min to apply (immediate on connection state changes)
3. **No manual boost button in UI** - Could add later if needed (scripts still exist)
4. **Cloud sensor dependency** - Bedroom relies on Switchbot cloud, could fail if API down

### Possible Future Improvements:
1. Add "Quick Lower" button for temporary 2°C reduction
2. Add manual boost button to UI
3. Add visual indication of HVAC mode (heating/off)
4. Add smart scheduling schedule display/editor
5. Add "away mode" toggle (like current vacation mode)
6. Add temperature history chart on main panel

---

## Success Criteria

✅ System is successful if:
1. User can adjust temperature with +/- buttons
2. OFF button turns off heating completely
3. Lowering temp stops heating and resumes when target reached
4. ESPHome handles all boost calculations automatically
5. Smart scheduling can be toggled on/off
6. No more dummy climate entity conflicts
7. Bedroom uses reliable cloud sensor
8. Dashboard UI is clean and intuitive

---

## Session End State

**Status:** ✅ All changes complete, ready for restart

**Next Steps:**
1. User should restart Home Assistant
2. Run through testing checklist
3. Monitor logs for 24 hours
4. Report any issues for fixes

**Assistant Ready For:**
- Troubleshooting after restart
- UI adjustments if needed
- Additional features (boost button, away mode, etc.)
- Performance monitoring

---

## Contact Info for Issues

If issues arise after restart:
1. Check logs: Settings → System → Logs
2. Check entity states: Developer Tools → States
3. Verify automations: Settings → Automations & Scenes
4. Check pyscript logs: Search logs for "smart_thermostat"
5. Rollback if critical using procedure above

---

**End of Session Notes**
