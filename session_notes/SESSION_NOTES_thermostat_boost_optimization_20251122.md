# Thermostat Boost Optimization - Session Notes
**Date**: November 22, 2025
**Session**: Switching from aggressive ESPHome climate control to simple efficient boost logic

---

## Problem Identified

### High Energy Consumption
- Living room heater consumed **13.69 kWh in one day** (should be ~6 kWh)
- ESPHome aggressive climate controller was keeping heater ON too much
- Boost calculation running **every 5 seconds** with overcompensation (+2°C to +7°C offsets)
- Result: **2x more electricity usage** than necessary

### Root Cause
The ESPHome climate controller (lines 707-774 in esphome-ensto.yaml) calculates aggressive boost offsets:
- Adds +2°C when below target
- Adds -5°C when above target
- Updates constantly (every 5 seconds)
- Over-engineered for simple heating needs

---

## Solution: Simple Boost Logic

### New Strategy
1. **Let Ensto thermostat work by itself** using its internal sensor
2. **Calibrate every 15 minutes** to keep internal sensor accurate (matches external)
3. **Check every 10 minutes** if intervention needed:
   - If `external_temp < (target - 1°C)`: Apply **+3°C boost** for 15 min
   - If `external_temp > (target + 1°C)`: Apply **-3°C boost** for 15 min
   - If within ±1°C of target: **Cancel boost** (let thermostat cycle naturally)

### Benefits
- ✓ Thermostat cycles naturally (energy efficient)
- ✓ Minimal intervention (only when >1°C off target)
- ✓ Fixed boost amount (+3°C) - proven from user's previous system
- ✓ Expected: **50% reduction in energy consumption**

---

## Changes Made

### 1. Backups Created
- `/config/session_notes/esphome-ensto.yaml.backup_YYYYMMDD_HHMMSS`
- `/config/session_notes/automations.yaml.backup_YYYYMMDD_HHMMSS`

### 2. ESPHome Configuration Changes
**File**: `/config/esphome-ensto/config/esphome-ensto.yaml`

**Lines 707-774**: Disabled aggressive climate controller boost calculation
- **What was removed**: Automatic boost calculation that ran every 5 seconds
- **Why**: Too aggressive, used excessive electricity
- **Replacement**: Simple Home Assistant automations (see below)

**IMPORTANT**: After changing esphome-ensto.yaml, you must:
```bash
cd /config/esphome-ensto
# Compile and upload to both devices:
esphome run bluetooth-proxy-2.yaml  # Living room
esphome run bluetooth-proxy.yaml     # Bedroom (if exists)
```

### 3. Re-enabled Calibration Automation
**File**: `/config/automations.yaml`

**What**: Uncommented the calibration automations (lines 1-38)
- "Calibrate Living Room Sensor (Timed)" - Every 15 minutes
- "Calibrate Bedroom Sensor (Timed)" - Every 15 minutes

**Why**: Internal sensor needs frequent calibration because it's near the heating element
- Reads too hot when heating
- Reads too cold when off for a while
- Calibration keeps it aligned with external sensor

### 4. New Simple Boost Automations
**File**: `/config/automations.yaml`

**Created**:
- "Living Room - Simple Boost Control" - Every 10 minutes
- "Bedroom - Simple Boost Control" - Every 10 minutes

**Logic**:
```python
IF external_temp < (target - 1.0):
    # Too cold - apply heating boost
    Call esphome.livingroom_set_livingroom_thermostat_temperature_boost_offset
    Data: boost_offset: 3.0, length_minutes: 15

ELIF external_temp > (target + 1.0):
    # Too hot - apply cooling boost (negative)
    Call esphome.livingroom_set_livingroom_thermostat_temperature_boost_offset
    Data: boost_offset: -3.0, length_minutes: 15

ELSE:
    # Within target range - cancel boost
    Call esphome.livingroom_set_livingroom_thermostat_temperature_boost_offset
    Data: boost_offset: 0.0, length_minutes: 0
```

---

## Configuration Details

### Smart Thermostat Schedule (Unchanged)
**File**: `/config/pyscript/smart_thermostat.py`
- Still controls target temperature based on time/day
- Work hours (07:00-16:00): Desired temp - 1°C reduction
- Home hours: Desired temp
- Runs every 5 minutes via automation

### Thermostat Physical Settings
- **Living room dial**: Set to ~22°C baseline
- **Bedroom dial**: Set to ~22°C baseline
- **Max heating power**: Living room 900W, Bedroom 750W
- **Electricity price**: €0.092/kWh

### Input Helpers Used
- `input_number.livingroom_desired_temp` - User's desired temperature
- `input_number.bedroom_desired_temp` - User's desired temperature
- `input_number.workday_temp_reduction` - Currently set to -1°C
- `input_boolean.enable_smart_scheduling` - Enable/disable smart scheduling

---

## How to Restore Original (If Needed)

### Restore ESPHome Aggressive Boost
1. Copy backup back:
   ```bash
   cp /config/session_notes/esphome-ensto.yaml.backup_* /config/esphome-ensto/config/esphome-ensto.yaml
   ```
2. Recompile and upload to devices
3. Disable new boost automations in Home Assistant

### Restore Automations
```bash
cp /config/session_notes/automations.yaml.backup_* /config/automations.yaml
```

---

## Testing Plan

### Day 1-3: Monitor Energy Usage
Compare to previous days:
- **Previous**: ~13 kWh/day living room
- **Expected**: ~6-7 kWh/day living room
- **Monitor**: `sensor.living_room_heater_daily_energy`

### Check Comfort
- Room should still reach target temperature
- May take slightly longer to warm up (less aggressive)
- Should cycle more naturally (ON/OFF instead of constant ON)

### Watch These Sensors
- `sensor.living_room_heater_power` - Should cycle 0W/900W
- `sensor.livingroom_temperature_boost_offset` - Should be 0, +3, or -3 (not huge values)
- `sensor.living_room_heater_daily_energy` - Daily kWh consumption
- `sensor.livingroom_daily_cost` - Daily cost in €

---

## Expected Results

### Energy Consumption
- **Living room**: 6-8 kWh/day (down from 13-14 kWh)
- **Bedroom**: 1-2 kWh/day (unchanged, already efficient)
- **Daily cost**: €0.55-0.92 for living room
- **Monthly savings**: ~€15-20 per room

### Comfort
- Temperature stability: ±1°C around target (acceptable)
- Warmup time: Slightly slower but still comfortable
- Thermostat cycling: More natural ON/OFF pattern

---

## Related Files

### ESPHome
- `/config/esphome-ensto/config/esphome-ensto.yaml` - Main template (modified)
- `/config/esphome/bluetooth-proxy-2.yaml` - Living room device config

### Home Assistant
- `/config/automations.yaml` - Calibration + boost automations (modified)
- `/config/pyscript/smart_thermostat.py` - Smart scheduling (unchanged)
- `/config/configuration.yaml` - Power tracking sensors, cost tracking

### Backups
- `/config/session_notes/esphome-ensto.yaml.backup_*`
- `/config/session_notes/automations.yaml.backup_*`

---

## Key Decisions

### Why +3°C Boost?
- User's proven value from previous system
- Provides enough heating push without being excessive
- 15 minute duration allows for natural cycling

### Why 10 Minute Check Interval?
- Heating is slow process (takes 10+ min to see change)
- Not too frequent (energy efficient)
- Responsive enough for comfort
- Previous system used similar frequency

### Why ±1°C Threshold?
- Prevents excessive boost cycling
- Allows natural thermostat control for fine adjustments
- Good balance between efficiency and comfort

### Why Keep Calibration at 15 Minutes?
- Internal sensor drifts quickly (near heating element)
- More frequent = more accurate thermostat behavior
- Doesn't interfere with boost since boost is now simple

---

## Troubleshooting

### If Energy Usage Still High
1. Check boost offset sensor - should be 0, +3, or -3 (not higher)
2. Check automation is actually running every 10 minutes
3. Verify thermostat physical dial is at reasonable baseline (~22°C)
4. Check for other issues (windows open, poor insulation, etc.)

### If Room Not Reaching Target
1. Increase boost offset from +3°C to +4°C
2. Reduce threshold from 1°C to 0.5°C
3. Check calibration is working (internal sensor = external sensor)

### If Temperature Oscillates
1. Increase threshold from 1°C to 1.5°C
2. Increase boost duration from 15 to 20 minutes
3. Check for drafts or heat sources affecting external sensor

---

**End of Session Notes**
