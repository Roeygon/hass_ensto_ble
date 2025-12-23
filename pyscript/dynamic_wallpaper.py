# Pyscript: dynamic_wallpaper.py
# Service: pyscript.update_dashboard_wallpaper
# Updates dashboard wallpaper based on time of day and weather conditions

def _get_weather_category() -> str:
    """Map current weather condition to wallpaper category (clear/cloudy/rain/snow/fog)."""
    condition = (state.get("sensor.openweathermap_condition") or "").strip().lower()

    # Map simple condition to wallpaper categories
    if condition == "sunny" or condition == "clear":
        return "clear"
    elif condition == "rainy" or condition == "pouring":
        return "rain"
    elif condition == "snowy" or condition == "snowy-rainy":
        return "snow"
    elif condition == "fog":
        return "fog"
    elif condition == "cloudy" or condition == "partlycloudy":
        return "cloudy"
    else:
        # Fallback to clear for any unknown conditions
        return "clear"

def _get_wallpaper_path() -> str:
    """Build wallpaper path based on time of day and weather."""
    # Get time of day
    time_of_day = (state.get("sensor.time_of_day_greeting") or "morning").strip().lower()

    # Get weather category
    weather_category = _get_weather_category()

    # Handle missing fog images for evening/night
    if weather_category == "fog" and time_of_day in ["evening", "night"]:
        # Fallback to cloudy for evening/night fog
        weather_category = "cloudy"

    # Build path
    filename = f"{time_of_day}_{weather_category}.png"
    return f"/local/wallpapers/{filename}"

@service("pyscript.update_dashboard_wallpaper")
def update_dashboard_wallpaper():
    """Update the dashboard wallpaper URL based on current time and weather."""
    try:
        wallpaper_url = _get_wallpaper_path()

        # Ensure we have a valid URL
        if not wallpaper_url or wallpaper_url == "":
            wallpaper_url = "/local/wallpapers/morning_clear.png"
            log.warning("Generated empty wallpaper URL, using default")

        # Update the helper entity - JavaScript will monitor this and update the background
        service.call(
            "input_text", "set_value",
            entity_id="input_text.dashboard_wallpaper_url",
            value=wallpaper_url
        )

        log.info(f"Updated wallpaper entity to: {wallpaper_url}")

    except Exception as e:
        log.error(f"Failed to update wallpaper: {e}")
        # Set a default wallpaper on error
        service.call(
            "input_text", "set_value",
            entity_id="input_text.dashboard_wallpaper_url",
            value="/local/wallpapers/morning_clear.png"
        )
