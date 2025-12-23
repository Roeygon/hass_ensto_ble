# Thermostat Dashboard Cards Enhancement - Session Notes
**Date**: October 19, 2025 (Updated: October 25, 2025)
**Session**: Enhanced thermostat cards with boost/relay/power monitoring using Simple Thermostat card
**Last Updated**: October 25, 2025 - Complete redesign with custom button-card layout

---

## Overview

Created multiple enhanced thermostat control card designs for the `dashboard-new` → `thermostat2` tab:

1. **Simple Thermostat cards** (October 19, 2025) - Compact cards with 6 sensors showing boost/relay/power
2. **Custom Button-Card Design** (October 25, 2025) - Modern, minimalist interface inspired by mobile thermostat apps

---

## Quick Reference (For Restart)

### Key Information - NEW DESIGN (October 25, 2025)
- **Dashboard**: `dashboard-new` (URL: `/dashboard-new`)
- **Tab**: `thermostat2` (Path: `/dashboard-new/thermostat2`)
- **Section**: Third section - "New Design" (`views[1].sections[2]`)
- **Modified Files**:
  - `/config/.storage/lovelace.dashboard_new` (lines 1135-1676)
  - `/config/scripts.yaml` (added MAX button scripts)
- **Card Type**: `custom:button-card` with custom_fields + `custom:mini-graph-card`

### Required Resources
1. `custom:button-card` (installed at `/config/www/community/button-card/button-card.js`)
2. `custom:mini-graph-card` (via HACS)
3. `card-mod` (installed at `/config/www/community/lovelace-card-mod/card-mod.js`)

### NEW Card Features (October 25, 2025)
Each room has a custom thermostat card with:
- **Power button** (upper left) - Toggle Heat/Off
- **MAX button** (upper right) - Set to 25°C for 30 minutes
- **Large temperature display** - Red when heating, white when idle
- **Arrow indicator** - Red ↑ (heating up) or Blue ↓ (cooling down)
- **Current temperature** - Smaller display below target
- **+/− buttons** - Adjust temp by 0.5°C
- **Room name & icon** - Bottom center
- **Temperature graph** - 24h history below card

### Scripts Created (October 25, 2025)
- `script.bedroom_thermostat_max` - Set bedroom to 25°C for 30 min
- `script.livingroom_thermostat_max` - Set living room to 25°C for 30 min

---

## Recent Changes

### October 25, 2025 - Complete Redesign with Custom Button-Card

**What Changed**:
- Created entirely new thermostat card design using `custom:button-card`
- Designed modern, minimalist interface matching mobile app aesthetics
- Added MAX button functionality with automated scripts
- Implemented dynamic color changes based on relay state
- Added directional arrow indicators for heating/cooling
- Created dark gradient background with glowing buttons

**New Features**:
1. **Power Button** (upper left, cyan):
   - Toggles HVAC mode between Heat and Off
   - Calls `climate.set_hvac_mode` service

2. **MAX Button** (upper right, cyan):
   - Sets temperature to 25°C for 30 minutes
   - Automatically restores previous temperature after 30 min
   - Calls `script.bedroom_thermostat_max` or `script.livingroom_thermostat_max`
   - Mode: restart (pressing again resets timer)

3. **Large Target Temperature Display** (center):
   - 80px font size
   - Dynamic color: Red when relay ON, White when relay OFF
   - Glowing text shadow effect
   - Shows `input_number.{room}_desired_temp`

4. **Arrow Indicator** (between temperatures):
   - Red chevron-up (↑) when target > current (heating needed)
   - Blue chevron-down (↓) when target < current (cooling down)
   - 40px icon size

5. **Current Temperature Display** (below arrow):
   - 40px font size
   - White color with slight transparency
   - Shows `sensor.{room}_room_temperature`

6. **Minus Button** (bottom left, blue):
   - 70x70px rounded button
   - Decrements desired temp by 0.5°C
   - Calls `input_number.decrement` service

7. **Plus Button** (bottom right, red):
   - 70x70px rounded button
   - Increments desired temp by 0.5°C
   - Calls `input_number.increment` service

8. **Room Name & Icon** (bottom center):
   - Bedroom: bed icon
   - Living Room: sofa icon
   - Subtle white color

**Design Details**:
- Background: Dark gradient (#1a1a2e → #16213e)
- Border radius: 20px
- Card height: 400px
- Button shadows: Colored glow effects
- All buttons have semi-transparent backgrounds
- Position: Absolute positioning using card_mod

**Files Modified**:
1. `/config/scripts.yaml`:
   - Added `bedroom_thermostat_max` script (lines 43-60)
   - Added `livingroom_thermostat_max` script (lines 62-79)

2. `/config/.storage/lovelace.dashboard_new`:
   - Added new section "New Design" (lines 1135-1676)
   - Contains 2 vertical-stack cards (Bedroom + Living Room)
   - Each stack has button-card + mini-graph-card

**To Reload**:
1. Reload scripts: Developer Tools → YAML → Reload Scripts
2. Hard refresh browser: Ctrl+F5 or Cmd+Shift+R

---

## Recent Changes (October 19, 2025)

### Migration from Mushroom Cards to Simple Thermostat

**What Changed**:
- Replaced complex `custom:stack-in-card` containing multiple Mushroom cards with simpler `vertical-stack` containing `custom:simple-thermostat`
- Updated power consumption sensor from `sensor.{room}_power_consumption_current_hour` to `sensor.{room}_power_consumption_previous_hour_kwh`
- Simplified card structure while maintaining all functionality

**Benefits**:
- Cleaner, more native-looking interface
- More compact design - all sensors display in a single row
- Easier to maintain and configure
- Better integration with Home Assistant's climate entity
- Reduced number of custom cards needed (no longer need mushroom-template-card, mushroom-chips-card, etc.)

**File Modified**: `/config/.storage/lovelace.dashboard_new` (lines 344-501)

---

## Current Implementation (Updated)

### **Using Simple Thermostat Card**

**File Modified**: `/config/.storage/lovelace.dashboard_new`

**Location**: `views[1].sections[1].cards` (second section, grid with 2 cards)

Both cards now use `custom:simple-thermostat` instead of Mushroom cards for a cleaner, more compact design.

---

## Card Structure (Current)

Each card (Bedroom & Living Room) is a `vertical-stack` containing:

### **1. Simple Thermostat Card** (`custom:simple-thermostat`)

**Configuration**:
```json
{
  "type": "custom:simple-thermostat",
  "entity": "climate.bedroom_thermostat", // or livingroom_thermostat
  "name": "Bedroom", // or "Living Room"
  "step_size": 0.5,
  "control": {
    "hvac": {
      "off": { "name": "Off", "icon": "mdi:power" },
      "heat": { "name": "Heat", "icon": "mdi:fire" }
    }
  },
  "sensors": [
    { "entity": "sensor.bedroom_room_temperature", "name": "Room" },
    { "entity": "sensor.bedroom_target_temperature", "name": "Target" },
    { "entity": "binary_sensor.bedroom_boost_status", "name": "Boost", "icon": "mdi:fire-alert" },
    { "entity": "sensor.bedroom_temperature_boost_offset", "name": "Offset", "icon": "mdi:thermometer-chevron-up" },
    { "entity": "binary_sensor.bedroom_relay_state", "name": "Relay", "icon": "mdi:electric-switch" },
    { "entity": "sensor.bedroom_power_consumption_previous_hour_kwh", "name": "Power (prev hour)", "icon": "mdi:flash" }
  ]
}
```

**Features**:
- Temperature control with ±0.5°C steps
- HVAC mode buttons (Off/Heat)
- Six sensor displays in compact row below controls:
  - **Room**: Current room temperature
  - **Target**: Calculated target temperature from pyscript
  - **Boost**: Boost status (on/off)
  - **Offset**: Boost temperature offset
  - **Relay**: Heating relay state
  - **Power (prev hour)**: Previous hour power consumption in kWh

### **2. Temperature Graph** (`custom:mini-graph-card`)

**Configuration**:
- **Entity 1**: `sensor.{room}_room_temperature`
  - Name: "Room Temperature"
  - Color: #4caf50 (green)
- **Entity 2**: `sensor.{room}_target_temperature`
  - Name: "Target Temperature"
  - Color: #ff9800 (orange)
- **Settings**:
  - Hours to show: 24
  - Line width: 3
  - Font size: 50
  - Animate: true
  - Show: name=false, icon=false, state=false, legend=false, fill=fade

---

## Entities Used

### Bedroom Thermostat Entities
- `climate.bedroom_thermostat` - Main climate entity
- `sensor.bedroom_room_temperature` - Current room temperature (calibrated)
- `sensor.bedroom_target_temperature` - Target temperature from pyscript
- `sensor.bedroom_temperature_boost_offset` - Current boost offset in °C
- `sensor.bedroom_temperature_boost_minutes_left` - Minutes remaining on boost
- `binary_sensor.bedroom_boost_status` - Boost active/inactive
- `binary_sensor.bedroom_relay_state` - Heating relay on/off
- `binary_sensor.bedroom_connection_status` - Device online/offline (not shown on card)
- `sensor.bedroom_power_consumption_current_hour` - Power used this hour (kWh)

### Living Room Thermostat Entities
- `climate.livingroom_thermostat` - Main climate entity
- `sensor.livingroom_room_temperature` - Current room temperature (calibrated)
- `sensor.livingroom_target_temperature` - Target temperature from pyscript
- `sensor.livingroom_temperature_boost_offset` - Current boost offset in °C
- `sensor.livingroom_temperature_boost_minutes_left` - Minutes remaining on boost
- `binary_sensor.livingroom_boost_status` - Boost active/inactive
- `binary_sensor.livingroom_relay_state` - Heating relay on/off
- `binary_sensor.livingroom_connection_status` - Device online/offline (not shown on card)
- `sensor.livingroom_power_consumption_current_hour` - Power used this hour (kWh)

---

## Entity Source (ESPHome Configuration)

All entities come from `/config/esphome-ensto/config/esphome-ensto.yaml`:

### Binary Sensors (lines 149-156)
```yaml
binary_sensor:
  - platform: template
    id: ${devicename}_connection_state
    name: "${ui_devicename} Connection status"
  - platform: template
    id: ${devicename}_relay_state
    name: "${ui_devicename} Relay state"
```

**Published from**: Real-time indication characteristic (lines 207-214)
- Reads heating relay state from byte 8 of BLE characteristic
- Updates when relay turns on/off

### Power Consumption Sensors (lines 365-417)
```yaml
sensor:
  - platform: ble_client
    id: ${devicename}_power_consumption_characteristic
    # Processes power consumption data from thermostat

  - platform: template
    name: "${ui_devicename} Power consumption current hour (kWh)"
    id: ${devicename}_power_consumption_current_hour
    unit_of_measurement: "kWh"
```

**Published from**: Power consumption characteristic
- Reads consumption ratio (0-100%) for current hour
- Multiplies by max heating power to get kWh
- Updates every 60 seconds (line 668)

### Boost Sensors
From previous session notes (SESSION_NOTES_thermostat_connection_fix_20251019.md):
- `sensor.{room}_temperature_boost_offset` - ESPHome calculated boost
- `sensor.{room}_temperature_boost_minutes_left` - Countdown timer
- `binary_sensor.{room}_boost_status` - Derived from boost minutes > 0

---

## Dashboard Location

**Dashboard**: `dashboard-new` (URL: `/dashboard-new`)
**Tab**: `thermostat2` (Path: `/dashboard-new/thermostat2`, Title: "Thermostats")
**Section**: Third section (index 2) - Grid with 2 cards side by side

**Full path in JSON**:
```
.storage/lovelace.dashboard_new
  → data.config.views[1]  (thermostat2 tab)
    → sections[2]  (third section)
      → cards[0]  (Bedroom Enhanced card)
      → cards[1]  (Living Room Enhanced card)
```

---

## Custom Cards Required

The following custom cards must be installed for the enhanced thermostat cards:

1. **custom:simple-thermostat** - Main thermostat control with sensor display
   - File location: `/config/www/simple-thermostat.js`
   - Must be added to Lovelace Resources: `/local/simple-thermostat.js` (type: module)

2. **custom:mini-graph-card** - Temperature history graph
   - Install via HACS or manually

**Note**: The dashboard also uses Mushroom cards in other sections (sections[0] and sections[1]), but the enhanced thermostat cards (sections[1]) now only require Simple Thermostat and Mini Graph Card.

---

## How to View the Cards

1. Navigate to Home Assistant
2. Click on "dashboard-new" dashboard (or go to `/dashboard-new`)
3. Click on "Thermostats" tab (icon: mdi:home-thermometer-outline)
4. Scroll to the bottom section
5. You should see two cards side by side:
   - "Bedroom Enhanced" (left)
   - "Living Room Enhanced" (right)

---

## Styling Details

### Stack-in-card configuration
```json
"keep": {
  "margin": false,
  "box_shadow": false,
  "background": false
}
```
- Removes spacing between internal cards
- Creates seamless single-card appearance

### Mushroom template card style
```
ha-card {
  padding-bottom: 1px !important;
}
```
- Reduces bottom padding for tighter layout

### Chips card style
```
ha-card {
  --chip-box-shadow: none;
  --chip-background: none;
}
```
- Removes chip shadows and backgrounds for cleaner look
- Alignment: justify (spreads chips across width)

---

## Testing & Validation

### Expected Behavior

**When heating is active:**
- Relay State chip: "Relay ON" (red icon)
- Icon on top card: Red fire icon
- Secondary text: "Currently: heating"
- Power consumption: Shows actual kWh value

**When boost is active:**
- Boost Status chip: "Boost: 15m" (orange icon, counts down)
- Boost Offset chip: Shows offset like "Offset: 4.0°"
- Relay is likely ON (red)

**When idle:**
- Relay State chip: "Relay OFF" (grey icon)
- Icon on top card: Grey home-thermometer icon
- Secondary text: "Currently: idle"
- Power consumption: Shows low/zero value

**Graph behavior:**
- Green line follows room temperature
- Orange line shows target temperature
- When heating: green line rises toward orange
- When idle: lines are close together

---

## Changes Made to Files

### File: `/config/.storage/lovelace.dashboard_new`

**Lines modified**: 592-862 (replaced "New section" placeholder)

**Change summary**:
- Replaced single heading card with two complete thermostat cards
- Added 5 sub-cards per thermostat (10 total)
- Added 4 chips per thermostat (8 total template chips)

**No restart required** - Storage mode dashboards load dynamically
**Action needed**: Browser refresh (Ctrl+F5 or Cmd+Shift+R)

---

## Differences from Existing Cards (sections[0] and sections[1])

The existing thermostat cards in sections[0] and sections[1] show:
- Boost status with countdown
- Current temperature chip
- Target temperature chip

The NEW enhanced cards show:
- Boost status AND boost offset (separate chips)
- Relay state (heating relay on/off)
- Power consumption (kWh current hour)
- Same graph and controls

**Why add new cards instead of modifying existing?**
- User requested new cards in the "New section" area
- Keeps original cards intact for comparison
- Allows A/B testing of different layouts

---

## Future Enhancements (Optional)

### 1. **Add Connection Status Indicator**
Could add chip showing if device is online:
```json
{
  "type": "template",
  "entity": "binary_sensor.bedroom_connection_status",
  "content": "{% if is_state('binary_sensor.bedroom_connection_status', 'on') %}Online{% else %}Offline{% endif %}",
  "icon": "mdi:connection",
  "icon_color": "{% if is_state('binary_sensor.bedroom_connection_status', 'on') %}green{% else %}red{% endif %}"
}
```

### 2. **Add Max Heating Power Display**
Show the configured max power:
- Entity: `sensor.bedroom_max_heating_power` (from ESPHome line 482-486)
- Display: "Max: 1000W"

### 3. **Add Price Information**
Show cost of current hour heating:
- Entity: `sensor.bedroom_price_current_hour` (from ESPHome)
- Display: "Cost: 0.XX€"

### 4. **Add Temperature Calibration Display**
Show calibration offset:
- Entity: `sensor.bedroom_temperature_calibration` (from ESPHome)
- Display: "Cal: +2.5°"

### 5. **Make Boost Tappable**
Change boost chip to toggle boost mode on tap (if boost control entities exist)

### 6. **Add Floor Temperature**
If floor sensor exists:
- Entity: `sensor.bedroom_floor_temperature`
- Display as additional chip or graph line

---

## Troubleshooting

### Issue: Cards not appearing after refresh

**Check:**
1. Did you hard refresh? (Ctrl+F5 or Cmd+Shift+R)
2. Try opening in incognito/private window
3. Check browser console for errors (F12 → Console tab)
4. Verify custom cards are installed (Settings → Dashboards → Resources)

**Fix:**
- Clear browser cache
- Check `/config/.storage/lovelace.dashboard_new` file wasn't corrupted
- Verify JSON is valid (check for syntax errors)

### Issue: Entities showing "unavailable" or "unknown"

**Check:**
1. Are thermostats connected? Check `binary_sensor.{room}_connection_status`
2. Is ESPHome device online? (Settings → Devices & Services → ESPHome)
3. Have sensors updated? Some update every 60 seconds, some every 2 minutes

**Fix:**
- Wait for sensors to populate (can take 1-2 minutes after connection)
- Restart ESPHome device if offline
- Check ESPHome logs for errors

### Issue: Cards look broken or unstyled

**Check:**
1. Are all custom cards installed?
2. Check Lovelace resources in Settings → Dashboards → Resources
3. Look for "Custom element doesn't exist" errors in browser console

**Fix:**
- Install missing custom cards via HACS
- Add `/local/simple-thermostat.js` as resource (type: module)
- Clear browser cache and reload

### Issue: Power consumption showing 0.00000 kWh

**Normal behavior when:**
- No heating occurred in the previous hour (showing previous hour data)
- Max heating power not configured in ESPHome device
- Sensor hasn't updated yet

**Check:**
- `sensor.{room}_max_heating_power` has a value (e.g., 1000W)
- `sensor.{room}_power_consumption_ratio_current_hour` shows percentage
- Relay was ON during previous hour (check `binary_sensor.{room}_relay_state`)
- Note: Card now shows **previous hour** consumption, not current hour

### Issue: Boost offset showing wrong value

**Expected behavior:**
- ESPHome calculates boost offset automatically (every 2 minutes)
- Value can be 0°C when at target temperature
- Value can be negative (-5°C) when overshooting
- Value can be high (+4°C to +6°C) when far from target

**Check:**
- Is smart thermostat automation running? (Should update target every 5 min)
- Check pyscript logs: `grep smart_thermostat /config/home-assistant.log`
- Verify external temperature sensor working: `sensor.{room}_temperature`

---

## Related Files

- `/config/.storage/lovelace.dashboard_new` - Dashboard configuration (modified)
- `/config/www/simple-thermostat.js` - Custom card (user added, not used yet)
- `/config/esphome-ensto/config/esphome-ensto.yaml` - ESPHome sensor definitions
- `/config/session_notes/SESSION_NOTES_smart_thermostat_20251018.md` - Smart thermostat system
- `/config/session_notes/SESSION_NOTES_thermostat_connection_fix_20251019.md` - Connection status and boost

---

## Complete Entity Reference

### Climate Entities
- `climate.bedroom_thermostat`
- `climate.livingroom_thermostat`

### Temperature Sensors
- `sensor.bedroom_room_temperature` - Current (calibrated)
- `sensor.bedroom_target_temperature` - Calculated by pyscript
- `sensor.bedroom_temperature` - External sensor (used for calibration)
- `sensor.livingroom_room_temperature`
- `sensor.livingroom_target_temperature`
- `sensor.livingroom_temperature`

### Boost Sensors
- `sensor.bedroom_temperature_boost_offset` - Auto-calculated by ESPHome
- `sensor.bedroom_temperature_boost_minutes_left` - Countdown
- `binary_sensor.bedroom_boost_status` - On/Off
- `sensor.livingroom_temperature_boost_offset`
- `sensor.livingroom_temperature_boost_minutes_left`
- `binary_sensor.livingroom_boost_status`

### Status Sensors
- `binary_sensor.bedroom_connection_status` - Device online/offline
- `binary_sensor.bedroom_relay_state` - Heating on/off
- `binary_sensor.livingroom_connection_status`
- `binary_sensor.livingroom_relay_state`

### Power Sensors
- `sensor.bedroom_power_consumption_previous_hour_kwh` - kWh last hour (displayed on card)
- `sensor.bedroom_power_consumption_current_hour` - kWh this hour
- `sensor.bedroom_power_consumption_ratio_current_hour` - Percentage (0-100)
- `sensor.bedroom_max_heating_power` - Max power in watts
- `sensor.livingroom_power_consumption_previous_hour_kwh` - kWh last hour (displayed on card)
- `sensor.livingroom_power_consumption_current_hour`
- `sensor.livingroom_power_consumption_ratio_current_hour`
- `sensor.livingroom_max_heating_power`

### Input Helpers (used by pyscript)
- `input_number.bedroom_desired_temp` - User's desired temperature
- `input_number.livingroom_desired_temp` - User's desired temperature
- `input_number.workday_temp_reduction` - Reduction amount (default 2.5°C)
- `input_boolean.input_boolean_sleep_focus_mode` - Vacation mode

---

## How the System Works Together

### 1. **User sets desired temperature**
- Via input helper: `input_number.{room}_desired_temp`
- Or directly via climate card temperature controls

### 2. **Pyscript calculates target temperature**
- Runs every 5 minutes (automation trigger)
- Considers: weekday/weekend, time of day, vacation mode
- Publishes to: `sensor.{room}_target_temperature`
- Calls: `climate.set_temperature` service

### 3. **ESPHome handles boost automatically**
- Runs every 2 minutes when target changes
- Calculates boost offset based on difference from target
- Far from target: +2°C to +4°C boost
- At target: 0°C boost
- Overshooting: -5°C boost (turns off heating)
- Publishes to: `sensor.{room}_temperature_boost_offset`

### 4. **Thermostat heats the room**
- Reads boost offset via Bluetooth
- Applies offset to internal target
- Turns relay ON when needed
- Relay state published to: `binary_sensor.{room}_relay_state`

### 5. **Dashboard shows real-time status**
- Temperature graph shows room temp approaching target
- Boost chips show active boost and offset
- Relay chip shows heating status
- Power chip shows energy consumption

---

## Summary

Created two enhanced thermostat control cards using **Simple Thermostat** card showing:
- ✅ Boost status with countdown timer (binary sensor)
- ✅ Boost offset value (temperature offset in °C)
- ✅ Heating relay state (ON/OFF indicator)
- ✅ Power consumption - **Previous hour** in kWh
- ✅ Room temperature display
- ✅ Target temperature display (calculated by pyscript)
- ✅ 24-hour temperature graph (room vs target)
- ✅ HVAC mode controls (Off/Heat with icons)
- ✅ Temperature setpoint controls (±0.5°C steps)

**Location**: `dashboard-new` → `Thermostats` tab → second section (grid with 2 cards side-by-side)

**Implementation**: Replaced complex Mushroom card stack with clean Simple Thermostat + Mini Graph setup

**No restart required** - just refresh browser (Ctrl+F5 / Cmd+Shift+R) to see changes.

---

## October 25, 2025 - Implementation Details

### Script Details

**Location**: `/config/scripts.yaml` (lines 43-79)

#### Bedroom MAX Script
```yaml
bedroom_thermostat_max:
  alias: Bedroom Thermostat MAX (25°C for 30min)
  sequence:
    - variables:
        saved_temp: "{{ states('input_number.bedroom_desired_temp') | float(20) }}"
    - service: input_number.set_value
      target:
        entity_id: input_number.bedroom_desired_temp
      data:
        value: 25
    - delay:
        minutes: 30
    - service: input_number.set_value
      target:
        entity_id: input_number.bedroom_desired_temp
      data:
        value: "{{ saved_temp }}"
  mode: restart
```

**How it works**:
1. Saves current desired temperature to variable
2. Sets desired temp to 25°C immediately
3. Waits 30 minutes
4. Restores original temperature
5. Mode `restart`: If MAX pressed again, timer resets

#### Living Room MAX Script
Same structure as bedroom, but for `input_number.livingroom_desired_temp`

### Button-Card Configuration Structure

**Main Card**: `custom:button-card`
- Entity: `climate.{room}_thermostat`
- Height: 400px
- Background: Gradient (#1a1a2e → #16213e)
- Border radius: 20px

**Custom Fields** (7 sub-cards):
1. `power_btn` - Upper left (20px, 20px)
2. `max_btn` - Upper right (20px from right, 20px from top)
3. `target_temp` - Center top (120px from top, centered)
4. `arrow` - Center middle (210px from top, centered)
5. `current_temp` - Center (260px from top, centered)
6. `minus_btn` - Bottom left (20px from bottom/left)
7. `plus_btn` - Bottom right (20px from bottom/right)

**Positioning**: Using `card_mod` with absolute positioning

### Dynamic Templating

**Target Temperature Color**:
```javascript
[[[ return states['binary_sensor.bedroom_relay_state'].state === 'on' ? '#ff6b6b' : '#ffffff' ]]]
```
- Red (#ff6b6b) when heating (relay ON)
- White (#ffffff) when idle (relay OFF)

**Arrow Direction & Color**:
```javascript
// Icon
[[[
  var target = parseFloat(states['input_number.bedroom_desired_temp'].state);
  var current = parseFloat(states['sensor.bedroom_room_temperature'].state);
  return target > current ? 'mdi:chevron-up' : 'mdi:chevron-down';
]]]

// Color
[[[
  var target = parseFloat(states['input_number.bedroom_desired_temp'].state);
  var current = parseFloat(states['sensor.bedroom_room_temperature'].state);
  return target > current ? '#ff6b6b' : '#64b5f6';
]]]
```
- Chevron-up + red when target > current (needs heating)
- Chevron-down + blue when target < current (cooling down)

**Power Button HVAC Toggle**:
```javascript
[[[ return entity.state === 'heat' ? 'off' : 'heat' ]]]
```
- If currently heating → turn off
- If currently off → turn on heat

### Entities Used by New Design

**Input Numbers** (controlled by +/− buttons):
- `input_number.bedroom_desired_temp`
- `input_number.livingroom_desired_temp`

**Climate Entities** (for power button):
- `climate.bedroom_thermostat`
- `climate.livingroom_thermostat`

**Relay Sensors** (for color changes):
- `binary_sensor.bedroom_relay_state`
- `binary_sensor.livingroom_relay_state`

**Temperature Sensors** (for display):
- `sensor.bedroom_room_temperature` (current temp)
- `sensor.livingroom_room_temperature` (current temp)

**Scripts** (for MAX button):
- `script.bedroom_thermostat_max`
- `script.livingroom_thermostat_max`

### Troubleshooting New Design

#### Issue: Cards not showing or broken layout

**Check**:
1. Is `custom:button-card` installed?
   ```bash
   ls /config/www/community/button-card/button-card.js
   ```
2. Is `card-mod` installed?
   ```bash
   ls /config/www/community/lovelace-card-mod/card-mod.js
   ```
3. Hard refresh browser (Ctrl+F5)

**Fix**:
- Install via HACS if missing
- Clear browser cache
- Check browser console (F12) for errors

#### Issue: MAX button not working

**Check**:
1. Scripts loaded?
   - Go to Developer Tools → YAML → Reload Scripts
2. Check script exists:
   ```bash
   grep "bedroom_thermostat_max" /config/scripts.yaml
   ```

**Fix**:
- Reload scripts in Home Assistant
- Check script syntax in `scripts.yaml`
- Verify script appears in Developer Tools → Services

#### Issue: Temperature not changing color when heating

**Check**:
1. Is relay state sensor working?
   ```
   states['binary_sensor.bedroom_relay_state'].state
   ```
2. Is thermostat actually heating?

**Fix**:
- Check ESPHome device connection
- Verify relay sensor is updating
- Check if entity name changed

#### Issue: Arrow not appearing or wrong direction

**Check**:
1. Are temperature sensors returning valid numbers?
2. Check sensor states in Developer Tools → States

**Fix**:
- Verify sensors exist and are numeric
- Check for "unavailable" or "unknown" states
- Wait for sensors to update

#### Issue: Buttons not responding

**Check**:
1. Check browser console for JavaScript errors
2. Verify entity IDs are correct
3. Test services manually in Developer Tools

**Fix**:
- Correct entity IDs in card config
- Ensure services are available
- Check permissions

### Color Palette Reference

**Cyan/Blue buttons** (Power, MAX, Minus):
- Color: `#64ffda` (cyan) or `#64b5f6` (light blue)
- Background: `rgba(100, 255, 218, 0.2)` or `rgba(100, 181, 246, 0.2)`
- Shadow: `0 4px 12px rgba(100, 255, 218, 0.3)`

**Red button** (Plus):
- Color: `#ff6b6b`
- Background: `rgba(255, 107, 107, 0.2)`
- Shadow: `0 4px 12px rgba(255, 107, 107, 0.3)`

**Target temperature**:
- Heating: `#ff6b6b` (red)
- Idle: `#ffffff` (white)

**Arrow**:
- Up (heating): `#ff6b6b` (red)
- Down (cooling): `#64b5f6` (light blue)

**Background gradient**:
- Start: `#1a1a2e` (dark blue-gray)
- End: `#16213e` (darker blue)

### Next Steps / Future Enhancements

1. **Add boost indicator** to new design
   - Show boost status with icon/badge
   - Display remaining boost time

2. **Add power consumption display**
   - Show current power usage
   - Display cost information

3. **Add schedule indicator**
   - Show if in workday reduction mode
   - Display next temperature change time

4. **Improve MAX button feedback**
   - Show countdown timer when MAX active
   - Add visual indicator that MAX mode is running

5. **Add haptic feedback** (for mobile)
   - Vibration on button press
   - Tactile response

6. **Create unified design**
   - Replace all old thermostat cards with new design
   - Remove old sections when satisfied with new design

7. **Add quick presets**
   - "Away" mode (15°C)
   - "Comfort" mode (22°C)
   - "Sleep" mode (19°C)

---

**End of Session Notes**
