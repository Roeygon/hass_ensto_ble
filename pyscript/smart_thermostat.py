# Pyscript: smart_thermostat.py
# Service: pyscript.smart_thermostat_control
# Smart thermostat control with scheduling, gradual warmup/cooldown, and automatic boost

from datetime import datetime

def _get_state_float(entity_id: str, default: float = 0.0) -> float:
    """Safely get a float state value."""
    try:
        s = state.get(entity_id)
        return float(s)
    except Exception:
        return default

def _is_device_connected(room: str) -> bool:
    """Check if the thermostat device is connected."""
    try:
        status = state.get(f"binary_sensor.{room}_connection_status")
        return status == "on"
    except Exception:
        log.warning(f"{room}: Unable to check connection status")
        return False

def _is_weekday() -> bool:
    """Check if today is a weekday (Mon-Fri)."""
    return datetime.now().weekday() < 5

def _is_vacation_mode() -> bool:
    """Check if vacation mode is enabled."""
    return state.get("input_boolean.input_boolean_sleep_focus_mode") == "on"

def _calculate_reduced_temp(desired_temp: float, reduction: float) -> float:
    """Calculate reduced temperature with floor of 18°C for energy savings."""
    reduced = desired_temp - reduction
    return max(18.0, reduced)


def _is_smart_scheduling_enabled() -> bool:
    """Check if smart scheduling is enabled."""
    return state.get("input_boolean.enable_smart_scheduling") == "on"

def _get_target_temperature(room: str) -> float:
    """
    Calculate target temperature based on time and day.

    SIMPLIFIED SCHEDULE for maximum energy savings:

    Weekday schedule (when smart scheduling enabled):
    - 07:00-16:00: Reduced temperature (desired - reduction, min 18°C floor)
    - 16:00-07:00: Desired temperature (comfort when home)

    Weekend schedule:
    - All day: Desired temperature

    If smart scheduling is disabled: always use desired temperature

    This simplified approach:
    - Maximizes time at reduced temp = maximum energy savings (10-15%)
    - Removes complex gradual transitions that wasted savings window
    - ESPHome boost system handles warmup automatically and aggressively
    - Allows different room temperatures (18°C floor instead of 21°C)
    """
    desired_temp = _get_state_float(f"input_number.{room}_desired_temp", 20.0)
    reduction = _get_state_float("input_number.workday_temp_reduction", 2.5)

    now = datetime.now()
    hour = now.hour

    # If smart scheduling is disabled, always use desired temp
    if not _is_smart_scheduling_enabled():
        log.info(f"{room}: Smart scheduling disabled, using desired temp: {desired_temp}°C")
        return desired_temp

    # Skip smart scheduling if vacation mode is on
    if _is_vacation_mode():
        log.info(f"{room}: Vacation mode active, maintaining desired temp: {desired_temp}°C")
        return desired_temp

    # Weekend: always use desired temperature
    if not _is_weekday():
        log.info(f"{room}: Weekend, using desired temp: {desired_temp}°C")
        return desired_temp

    # Weekday simplified scheduling: Work hours vs Home hours
    if 7 <= hour < 16:
        # Work hours (7am-4pm): Reduced temperature for energy savings
        target = _calculate_reduced_temp(desired_temp, reduction)
        log.info(f"{room}: Work hours, reduced to {target}°C (floor: 18°C, saving energy)")
        return target
    else:
        # Home hours (4pm-7am): Comfort temperature
        log.info(f"{room}: Home time, using desired temp: {desired_temp}°C")
        return desired_temp


def _control_room(room: str):
    """
    Control temperature for a specific room.

    Sets only the target temperature. ESPHome automatically handles boost offset
    calculation and application based on:
    - Difference between external sensor and internal sensor
    - Temperature calibration
    - Distance from target (overcompensation when far, gentle when close)

    See /config/esphome-ensto/config/esphome-ensto.yaml:707-774 for boost logic.

    Special handling:
    - If desired_temp <= 15°C: Turn thermostat OFF (user clicked OFF button)
    - Otherwise: Ensure thermostat is ON and set target temperature
    """
    try:
        # Check if device is connected
        if not _is_device_connected(room):
            log.warning(f"{room}: Device not connected, skipping control")
            return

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

        # Get target temperature based on schedule
        target_temp = _get_target_temperature(room)

        # Ensure thermostat is in HEAT mode and set temperature
        service.call(
            "climate",
            "set_hvac_mode",
            entity_id=f"climate.{room}_thermostat",
            hvac_mode="heat"
        )
        service.call(
            "climate",
            "set_temperature",
            entity_id=f"climate.{room}_thermostat",
            temperature=target_temp
        )
        log.info(f"{room}: Set target temperature to {target_temp}°C (ESPHome handles boost)")

    except Exception as e:
        log.error(f"{room}: Error controlling thermostat - {e}")

@service("pyscript.smart_thermostat_control")
def smart_thermostat_control(room: str = "all"):
    """
    Smart thermostat control with scheduling and automatic boost.

    Args:
        room: "livingroom", "bedroom", or "all" (default)
    """
    log.info(f"Smart thermostat control triggered for: {room}")

    if room == "all" or room == "livingroom":
        _control_room("livingroom")

    if room == "all" or room == "bedroom":
        _control_room("bedroom")

    log.info("Smart thermostat control completed")
