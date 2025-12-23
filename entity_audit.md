# Entity Audit - Heating System

## SHOULD EXIST - Core Sensors (from ESPHome)

### Living Room Thermostat
- ✓ `binary_sensor.livingroom_connection_status` - BLE connection state
- ✓ `binary_sensor.livingroom_relay_state` - Heater ON/OFF
- ✓ `climate.livingroom_thermostat` - Main thermostat control
- ✓ `sensor.livingroom_temperature_boost_offset` - Current boost offset
- ✓ `sensor.livingroom_temperature_boost_minutes_left` - Boost timer
- ✓ `sensor.livingroom_max_heating_power` - Max power (900W)
- ✓ `sensor.livingroom_temperature` - Room temp from external sensor

### Bedroom Thermostat
- ✓ `binary_sensor.bedroom_connection_status` - BLE connection state
- ✓ `binary_sensor.bedroom_relay_state` - Heater ON/OFF
- ✓ `climate.bedroom_thermostat` - Main thermostat control
- ✓ `sensor.bedroom_temperature_boost_offset` - Current boost offset
- ✓ `sensor.bedroom_temperature_boost_minutes_left` - Boost timer
- ✓ `sensor.bedroom_max_heating_power` - Max power (750W)
- ✓ `sensor.bedroom_temperature_2` - Room temp from external sensor

## SHOULD EXIST - Template Sensors (from configuration.yaml)

### Power Sensors
- `sensor.living_room_heater_power` - Instantaneous power (W)
- `sensor.bedroom_heater_power` - Instantaneous power (W)

### Energy Sensors (Integration Platform)
- `sensor.living_room_heater_energy` - Accumulated energy (kWh)
- `sensor.bedroom_heater_energy` - Accumulated energy (kWh)

### Daily Energy (Utility Meter)
- `sensor.living_room_daily_energy` - Resets at midnight
- `sensor.bedroom_daily_energy` - Resets at midnight

### Cost Sensors
- `sensor.living_room_total_cost` - Total cost (€)
- `sensor.bedroom_total_cost` - Total cost (€)
- `sensor.total_heating_cost` - Combined cost (€)

### Boost Tracking
- `binary_sensor.livingroom_boost_active` - Is boost currently active (offset > 0.5)
- `binary_sensor.bedroom_boost_active` - Is boost currently active (offset > 0.5)
- `sensor.living_room_boost_hours_today` - Hours boost was active today
- `sensor.bedroom_boost_hours_today` - Hours boost was active today
- `sensor.living_room_boost_count_today` - Times boost activated today
- `sensor.bedroom_boost_count_today` - Times boost activated today

## SHOULD NOT EXIST - Old/Orphaned Sensors

These should be deleted if they exist:
- ❌ `sensor.living_room_heater_daily_cost` - Old template
- ❌ `sensor.bedroom_heater_daily_cost` - Old template
- ❌ `sensor.living_room_heater_monthly_cost` - Old template
- ❌ `sensor.bedroom_heater_monthly_cost` - Old template
- ❌ `sensor.total_heaters_daily_cost` - Old template
- ❌ `sensor.total_heaters_monthly_cost` - Old template
- ❌ `sensor.bedroom_daily_cost` - Old duplicate
- ❌ `sensor.living_room_daily_cost` - Old duplicate
- ❌ `sensor.total_daily_heating_cost` - Old duplicate
- ❌ All `sensor.heater_*` entities from old integration (if any exist)

## AUTOMATIONS

- `automation.living_room_simple_boost_control` - Should be enabled
- `automation.bedroom_simple_boost_control` - Should be enabled
- `automation.living_room_calibration_automation` - Should be enabled (every 15 min)
- `automation.bedroom_calibration_automation` - Should be enabled (every 15 min)

## CHECK LIST

Go through your entities in Settings → Devices & Services → Entities and:

1. **Delete** any sensors marked ❌ above
2. **Verify** sensors marked with entity names exist and show values
3. **Check** if these are unavailable/missing:
   - Energy sensors
   - Power sensors
   - Boost tracking sensors
4. **Report back** which ones are missing or not working
