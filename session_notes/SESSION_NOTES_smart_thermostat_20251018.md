# Smart Thermostat System - Session Notes
**Date**: October 18, 2025
**Session**: Implementation of intelligent thermostat scheduling with automatic boost control

---

## Overview

Created a comprehensive smart thermostat system using pyscript that manages living room and bedroom temperatures with:
- Weekday/weekend scheduling
- Gradual night temperature reduction
- Gradual morning warmup before arrival home
- Automatic boost mode control
- Vacation mode support
- Energy savings during work hours

---

## Files Created/Modified

### 1. **New Pyscript**: `/config/pyscript/smart_thermostat.py`
Main intelligent thermostat control script.

**Service**: `pyscript.smart_thermostat_control`

**Parameters**:
- `room`: "livingroom", "bedroom", or "all" (default)

**Key Features**:
- Weekday/weekend detection using Python `datetime.now().weekday()`
- Time-based temperature scheduling
- Automatic boost calculation based on temperature difference
- 21°C minimum temperature floor during reductions
- Gradual temperature changes to avoid sudden heating spikes

### 2. **Configuration Updates**: `/config/configuration.yaml`

Added input helpers:
```yaml
input_number:
  livingroom_desired_temp:
    name: Living Room Desired Temperature
    min: 15
    max: 25
    step: 0.5
    unit_of_measurement: "°C"
    icon: mdi:thermometer

  bedroom_desired_temp:
    name: Bedroom Desired Temperature
    min: 15
    max: 25
    step: 0.5
    unit_of_measurement: "°C"
    icon: mdi:thermometer

  workday_temp_reduction:
    name: Workday Temperature Reduction
    min: 0
    max: 5
    step: 0.5
    initial: 2.5
    unit_of_measurement: "°C"
    icon: mdi:thermometer-minus
```

### 3. **Automation**: `/config/automations.yaml`

Added automation `smart_thermostat_periodic_control`:
- Triggers every 5 minutes
- Triggers on Home Assistant start
- Triggers when any desired temperature setting changes
- Calls `pyscript.smart_thermostat_control` with `room: all`
- Mode: `restart` (cancels previous run if still running)

---

## Temperature Schedule

### Weekday Schedule (Monday-Friday)

| Time Period | Temperature Setting | Description |
|-------------|-------------------|-------------|
| **23:00-07:00** | Gradual reduction | Gradually reduces from desired temp to (desired - reduction), but never below 21°C |
| **07:00-14:00** | Reduced temp | Maintains reduced temperature (desired - reduction), minimum 21°C |
| **14:00-17:00** | Gradual warmup | Gradually increases from reduced temp back to desired temp |
| **17:00-23:00** | Desired temp | Maintains user's desired temperature |

### Weekend Schedule (Saturday-Sunday)
- **All day**: Maintains desired temperature

### Vacation Mode
- When `input_boolean.input_boolean_sleep_focus_mode` is **ON**
- Maintains desired temperature 24/7 (ignores schedule)

---

## Temperature Reduction Logic

### Night Reduction (23:00-07:00)
```python
# Gradual reduction over 8 hours
# Example: If desired = 23°C, reduction = 2.5°C
# 23:00 -> starts at 23°C
# 03:00 -> approximately 21.25°C (midpoint)
# 07:00 -> reaches 21°C (floor)
```

**Key Points**:
- 8-hour reduction period
- Linear interpolation based on time progress
- Hard floor at 21°C (never goes below)
- Smooth transition to avoid sudden temperature drops

### Gradual Warmup (14:00-17:00)
```python
# Gradual increase over 3 hours
# Example: If reduced temp = 21°C, desired = 23.5°C
# 14:00 -> starts at 21°C
# 15:30 -> approximately 22.25°C (midpoint)
# 17:00 -> reaches 23.5°C (desired)
```

**Key Points**:
- 3-hour warmup period
- Linear interpolation based on time progress
- Arrives at desired temperature by 17:00 when users typically return home

---

## Automatic Boost Control

### Boost Calculation
```python
estimated_heating_rate = 0.3  # °C per minute
safety_margin_minutes = 2

# Only boost if difference > 0.2°C
if (target_temp - current_temp) > 0.2:
    boost_offset = diff × 2
    duration = (diff / heating_rate) + safety_margin
```

### Example Scenarios

**Scenario 1**: Room at 20°C, target 22°C
- Difference: 2°C
- Boost offset: 4°C
- Duration: ~9 minutes
- Result: Rapid heating to reach target

**Scenario 2**: Room at 21.8°C, target 22°C
- Difference: 0.2°C
- Boost offset: 0°C
- Duration: 0 minutes
- Result: No boost needed, temperature nearly at target

**Scenario 3**: Room already at target
- Difference: ≤0.2°C
- Boost offset: 0°C
- Result: No heating action

---

## ESPHome Service Calls

The pyscript calls these ESPHome services:

### Set Temperature Setpoint
```python
service.call(
    "esphome",
    f"{room}_set_{room}_thermostat_temperature_setpoint",
    temperature=target_temp
)
```

**Services Used**:
- `esphome.livingroom_set_livingroom_thermostat_temperature_setpoint`
- `esphome.bedroom_set_bedroom_thermostat_temperature_setpoint`

### Set Boost
```python
service.call(
    "esphome",
    f"{room}_set_{room}_thermostat_temperature_boost_offset",
    boost_offset=boost_offset,
    length_minutes=length_minutes
)
```

**Services Used**:
- `esphome.livingroom_set_livingroom_thermostat_temperature_boost_offset`
- `esphome.bedroom_set_bedroom_thermostat_temperature_boost_offset`

---

## Sensors Used

### Per Room (livingroom/bedroom)
- `sensor.{room}_room_temperature` - Current room temperature
- `input_number.{room}_desired_temp` - User's desired temperature setting

### Global
- `input_number.workday_temp_reduction` - How much to reduce during work hours
- `input_boolean.input_boolean_sleep_focus_mode` - Vacation mode toggle

---

## Key Design Decisions

### 1. **21°C Minimum Floor**
- User requested temperature not go below 21°C during night reduction
- Prevents excessive cooling for comfort and energy efficiency
- Implemented with `max(calculated_temp, 21.0)`

### 2. **Gradual Changes vs. Sudden Jumps**
- Night reduction: 8 hours (23:00-07:00) for smooth cooling
- Morning warmup: 3 hours (14:00-17:00) for efficient heating before arrival
- Prevents excessive boost usage and heating spikes

### 3. **07:00 Start Time (Not 08:00)**
- User specifically requested 07:00 as work day start
- Temperature reduction maintained from 07:00-14:00 during work hours

### 4. **5-Minute Update Interval**
- Automation runs every 5 minutes
- Provides responsive temperature control
- Not too frequent to cause excessive ESPHome calls

### 5. **Vacation Mode Integration**
- Uses existing `input_boolean.input_boolean_sleep_focus_mode`
- When enabled, ignores all scheduling and maintains desired temp
- Allows users to override smart scheduling when on vacation

### 6. **Pyscript vs. Automations**
- User preferred pyscript over complex YAML automations
- Easier to read, maintain, and debug
- Better for complex logic with calculations
- Follows pattern of existing pyscripts (dynamic_wallpaper.py, full_dynamic_greeting.py)

---

## How to Use

### Setting Desired Temperatures
1. Go to Settings → Devices & Services → Helpers
2. Find "Living Room Desired Temperature" and "Bedroom Desired Temperature"
3. Set your preferred temperatures (15-25°C range)

### Adjusting Work Hour Reduction
1. Find "Workday Temperature Reduction" helper
2. Set how much to reduce during work hours (default: 2.5°C)
3. Remember: temperature won't go below 21°C regardless of this setting

### Enabling Vacation Mode
1. Toggle `input_boolean.input_boolean_sleep_focus_mode` to ON
2. System will maintain desired temp 24/7
3. Toggle OFF to resume smart scheduling

### Manual Override
- You can still manually adjust thermostats
- Smart control will take over again at next 5-minute interval
- To permanently override, enable vacation mode

---

## Testing & Validation

### To Test the System

1. **Reload Home Assistant**:
   - Developer Tools → YAML → Reload Automations
   - Developer Tools → YAML → Reload Pyscript (or restart HA)

2. **Check Pyscript Logs**:
   ```bash
   grep "smart_thermostat" /config/home-assistant.log
   ```

3. **Manually Trigger**:
   - Developer Tools → Services
   - Call `pyscript.smart_thermostat_control`
   - Data: `room: all` (or specific room)

4. **Monitor Behavior**:
   - Check current temperature vs. target
   - Verify boost mode activates when needed
   - Confirm schedule changes at expected times

### Expected Log Output
```
smart_thermostat: Smart thermostat control triggered for: all
smart_thermostat: livingroom: Work hours, reduced to 21.0°C (floor: 21°C)
smart_thermostat: livingroom: Set target temperature to 21.0°C
smart_thermostat: livingroom: Boost needed - diff: 1.5°C, offset: 3.0°C, duration: 7min
smart_thermostat: bedroom: Work hours, reduced to 21.0°C (floor: 21°C)
smart_thermostat: bedroom: Set target temperature to 21.0°C
smart_thermostat: bedroom: No boost needed - diff: 0.1°C
smart_thermostat: Smart thermostat control completed
```

---

## Existing Automations (Still Active)

These existing automations remain in place and work alongside the smart thermostat:

### Temperature Calibration
- **Calibrate Living Room Sensor (Timed)** - Every 15 minutes
- **Calibrate Bedroom Sensor (Timed)** - Every 15 minutes

Purpose: Calibrates thermostat internal sensors using external temperature sensors

### Old Boost Control (Can be Removed)
- **Living Room - Control Boost on Heat Mode**
- **Turn Off Living Room Boost When Target Reached**
- **Bedroom - Control Boost on Heat Mode**
- **Turn Off Bedroom Boost When Target Reached**

**Note**: These old boost automations can likely be disabled now since the smart thermostat pyscript handles boost control. However, they're left active for now to avoid breaking existing functionality.

---

## Future Enhancements (Optional)

### Possible Improvements:
1. **Dashboard Integration**
   - Add thermostat cards to main dashboard
   - Show current schedule status
   - Display next temperature change time

2. **Learning Heating Rate**
   - Track actual heating performance
   - Adjust `estimated_heating_rate` automatically
   - Optimize boost duration based on real data

3. **Weather Integration**
   - Reduce temperature more on sunny days (solar gain)
   - Pre-heat more on very cold days
   - Use weather forecast for smarter scheduling

4. **Presence Detection**
   - Integrate with phone presence sensors
   - Adjust schedule if you come home early/late
   - Skip reduction if already home during work hours

5. **Energy Cost Optimization**
   - Integrate with electricity price sensors
   - Heat more during cheap hours
   - Reduce during expensive peak hours

6. **Per-Room Schedules**
   - Different schedules for bedroom vs. living room
   - Example: Keep bedroom cooler during day since unused

7. **Holiday Calendar Integration**
   - Automatically detect public holidays
   - Use weekend schedule on holidays
   - No need to manually toggle vacation mode

---

## Troubleshooting

### System Not Changing Temperature
1. Check if vacation mode is enabled (should be OFF for scheduling)
2. Verify automation is running: Developer Tools → Automations → "Smart Thermostat - Periodic Control"
3. Check pyscript logs for errors
4. Manually trigger service to test

### Temperature Going Below 21°C
- Should not happen - check pyscript logic in `_calculate_night_temp()`
- Verify `input_number.workday_temp_reduction` value
- Check logs for calculated target temperatures

### Boost Not Working
1. Check temperature difference (must be > 0.2°C)
2. Verify thermostat is in "heat" mode
3. Check ESPHome service availability
4. Review boost calculation in logs

### Wrong Schedule Applied
1. Verify server timezone is correct
2. Check weekday detection in logs
3. Confirm current time is correct: `datetime.now().hour`

---

## Related Files

- `/config/pyscript/smart_thermostat.py` - Main pyscript
- `/config/configuration.yaml` - Input number helpers
- `/config/automations.yaml` - Trigger automation
- `/config/scripts.yaml` - Old boost scripts (can be deprecated)
- `/config/esphome-ensto/config/esphome-ensto.yaml` - Thermostat ESPHome config

---

## Notes

- The smart thermostat system respects the existing temperature calibration automations
- All temperature changes are logged for debugging and monitoring
- The system is designed to work with Ensto thermostats via ESPHome
- Vacation mode uses existing `input_boolean.input_boolean_sleep_focus_mode` entity
- The pyscript follows the same coding style as other pyscripts in the system

---

**End of Session Notes**
