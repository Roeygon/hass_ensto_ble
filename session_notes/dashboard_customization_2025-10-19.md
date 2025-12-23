# Dashboard Customization Session Notes
**Date:** 2025-10-19
**Dashboard:** Home (conditional_test)
**File:** `/config/.storage/lovelace.conditional_test`

## Overview
Customized the Home dashboard (URL: `/home`) with various improvements to navigation tiles, thermostat controls, battery indicators, and layout optimization for iPad display.

---

## Changes Made

### 1. Navigation Tiles (Main View)

#### Battery Icon - Dynamic Color Status
**Location:** Line 281
**Configuration:**
```json
"icon_color": "{% set batteries = states.sensor | selectattr('attributes.device_class', 'defined') | selectattr('attributes.device_class', 'eq', 'battery') | selectattr('state', 'match', '^\\d+$') | map(attribute='state') | map('int', default=100) | list %}{% if batteries | select('lt', 20) | list | length > 0 %}red{% elif batteries | select('lt', 50) | list | length > 0 %}yellow{% else %}green{% endif %}"
```

**Thresholds:**
- 🔴 Red: Below 20% (critical)
- 🟡 Yellow: 20-49% (warning)
- 🟢 Green: 50% and above (good)

#### All Navigation Icons - Blue Color
**Icons updated:** Blinds, Thermostats, Doorbell, Bedroom, Livingroom
**Configuration:** `"icon_color": "blue"`

#### Temperature Text - Increased Size
**Entities:** Bedroom and Livingroom temperature tiles
**Configuration:**
```json
"card_mod": {
  "style": "ha-tile-info { --primary-text-size: 24px; font-weight: 600; }"
}
```

---

### 2. Battery State Card (Battery View)

**Location:** Lines 707-723
**Configuration:**
```json
{
  "type": "custom:battery-state-card",
  "colors": {
    "steps": [
      { "value": 20, "color": "red" },
      { "value": 50, "color": "yellow" },
      { "value": 100, "color": "green" }
    ]
  }
}
```

**Note:** Matches the same thresholds as the navigation tile battery icon

---

### 3. Thermostat View - Complete Migration to Tiles

#### Thermostat Controls (Previously thermostat cards)
**Location:** Lines 515-548
**Type:** `tile` (was `thermostat`)

**Features:**
- Climate HVAC modes control
- Target temperature adjustment
- **Boost information display** (read-only):
  ```json
  "state_content": [
    "current_temperature",
    "{% if is_state('binary_sensor.bedroom_boost_status', 'on') %}Boost: {{ states('sensor.bedroom_temperature_boost_minutes_left') }} min left | Target: +{{ states('sensor.bedroom_temperature_boost_offset') }}°C{% else %}No boost active{% endif %}"
  ]
  ```

**Important:**
- Thermostat controls the base desired temperature only
- Boost details are display-only (does NOT control boost offset/time)

#### Workday Reduction (Previously mushroom-number-card)
**Location:** Lines 554-565
**Type:** `tile` with `numeric-input` feature
**Configuration:**
```json
{
  "type": "tile",
  "entity": "input_number.workday_temp_reduction",
  "name": "Workday Reduction",
  "icon": "mdi:briefcase-minus",
  "features": [
    {
      "type": "numeric-input",
      "style": "buttons"
    }
  ]
}
```

#### Vacation Mode (Previously mushroom-entity-card)
**Location:** Lines 566-571
**Type:** `tile`
**Configuration:**
```json
{
  "type": "tile",
  "entity": "input_boolean.input_boolean_sleep_focus_mode",
  "name": "Vacation Mode",
  "icon": "mdi:sunglasses"
}
```

#### Removed Cards
- **Old boost details entities cards** (Bedroom and Living room boost status, time left, offset)
- Reason: Information now integrated into thermostat tiles

---

### 4. Layout Optimization - Full Screen iPad Display

**All Views Updated:** Main (Panel), Blinds, Thermostat, Doorbell, Battery

#### Grid Layout Configuration
**Changed from:**
```json
"layout": {
  "width": 1920,
  "height": 1200,
  "grid-template-columns": "25% 75%"
}
```

**Changed to:**
```json
"layout": {
  "grid-template-columns": "25% 75%",
  "grid-template-rows": "100vh"
}
```

#### Left Column Styling
**Location:** Lines 20-22
**Configuration:**
```json
"card_mod": {
  "style": "ha-card { height: 100vh; display: flex; flex-direction: column; }"
}
```

**Benefits:**
- Responsive viewport-based sizing (100vh = 100% viewport height)
- Cards now fill entire screen from top to bottom
- Adapts to actual iPad screen dimensions

---

## Files Modified

1. `/config/.storage/lovelace.conditional_test` - Main dashboard configuration

---

## Theme & Settings

- **Theme:** ios-dark-mode
- **Kiosk Mode:** Enabled (hides header for non-admins)
- **Grid Layout:** 25% left column / 75% right column
- **Target Device:** iPad

---

## Quick Reference - Entity IDs

### Battery Sensors
- `binary_sensor.low_battery_alert` - Main battery alert sensor
- All battery sensors with `device_class: battery`

### Thermostat Entities
- `climate.bedroom_thermostat`
- `climate.livingroom_thermostat`
- `binary_sensor.bedroom_boost_status`
- `binary_sensor.livingroom_boost_status`
- `sensor.bedroom_temperature_boost_minutes_left`
- `sensor.livingroom_temperature_boost_minutes_left`
- `sensor.bedroom_temperature_boost_offset`
- `sensor.livingroom_temperature_boost_offset`

### Control Entities
- `input_number.workday_temp_reduction`
- `input_boolean.input_boolean_sleep_focus_mode`

### Temperature Sensors
- `sensor.bedroom_temperature_with_fallback`
- `sensor.livingroom_temperature`
- `sensor.livingroom_room_temperature`
- `sensor.bedroom_room_temperature`
- `sensor.livingroom_target_temperature`
- `sensor.bedroom_target_temperature`

---

## Testing Checklist

- [ ] Battery icon shows correct color based on battery levels
- [ ] Navigation tile icons are all blue (except battery which is dynamic)
- [ ] Temperature text is larger and more visible
- [ ] Thermostat tiles show boost information correctly
- [ ] Thermostat controls adjust desired temperature (not boost)
- [ ] Workday reduction tile has working +/- buttons
- [ ] Vacation mode tile toggles correctly
- [ ] All views fill entire iPad screen (no empty space at bottom)
- [ ] Layout is responsive to iPad viewport

---

## Future Considerations

- Consider adding boost control buttons if needed (currently display-only)
- Monitor battery threshold performance (20%/50% may need adjustment)
- Could add collapsible sections for good batteries (>50%) in battery state card
- Temperature graph could be expanded if more screen space needed

---

## Notes

- All changes maintain backward compatibility with existing automations
- No changes to backend sensors or entities
- Only frontend/UI modifications
- Dashboard should be refreshed (hard refresh/clear cache) to see changes
