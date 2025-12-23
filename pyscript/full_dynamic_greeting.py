# Pyscript: full_dynamic_greeting.py
# Service you will call from an automation: pyscript.full_dynamic_greeting_update

from datetime import datetime
import random

# spoken hour names (0-23)
H_WORD = {
    0: "midnight", 1: "one", 2: "two", 3: "three", 4: "four",
    5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine",
    10: "ten", 11: "eleven", 12: "noon", 13: "one", 14: "two",
    15: "three", 16: "four", 17: "five", 18: "six", 19: "seven",
    20: "eight", 21: "nine", 22: "ten", 23: "eleven"
}

def _get_attr(entity_id: str):
    st = state.getattr(entity_id)
    return st if isinstance(st, dict) else {}

def _get_state_float(entity_id: str, default: float = 0.0) -> float:
    try:
        s = state.get(entity_id)
        return float(s)
    except Exception:
        return default

def _get_temp_with_fallback(sensor_name: str, default: float = 0.0) -> float:
    """Get temperature from primary sensor, fallback to _2 sensor if unavailable."""
    try:
        primary = state.get(sensor_name)
        if primary not in ['unavailable', 'unknown', None, '']:
            return float(primary)
        # Try fallback sensor
        fallback_sensor = sensor_name.replace('temperature', 'temperature_2')
        fallback = state.get(fallback_sensor)
        if fallback not in ['unavailable', 'unknown', None, '']:
            return float(fallback)
        return default
    except Exception:
        return default

def _first_rain_time(hourly: list) -> str | None:
    if not isinstance(hourly, list):
        return None
    for h in hourly:
        try:
            rain = h.get("rain", {})
            amt = float(rain.get("1h", 0) or 0)
            if amt > 0:
                dt = int(h.get("dt", 0) or 0)
                hour_num = datetime.fromtimestamp(dt).hour
                return H_WORD.get(hour_num)
        except Exception:
            continue
    return None

def _pop_percent(hourly: list) -> int:
    try:
        if isinstance(hourly, list) and hourly and "pop" in hourly[0]:
            return int(round((hourly[0]["pop"] or 0) * 100))
    except Exception:
        pass
    return 0

def _get_current_condition_with_emoji(tod: str) -> tuple[str, str]:
    """Get current condition from sensor and add appropriate emoji."""
    cond = (state.get("sensor.openweathermap_weather") or "").strip().lower()
    is_night = (tod == "night")

    # Add emoji based on condition keywords
    if "clear" in cond:
        emoji = "🌙" if is_night else "☀️"
    elif "cloud" in cond:
        if "few" in cond or "scattered" in cond:
            emoji = "🌤️"
        else:
            emoji = "☁️"
    elif "rain" in cond or "drizzle" in cond:
        emoji = "🌧️"
    elif "snow" in cond:
        emoji = "❄️"
    elif "thunder" in cond or "storm" in cond:
        emoji = "⛈️"
    elif "fog" in cond or "mist" in cond:
        emoji = "🌫️"
    else:
        emoji = "☁️"

    return cond, emoji

def _today_line_from_owm(hourly: list) -> str | None:
    """Get today's forecast from OpenWeatherMap with flowing narrative and time-specific warnings."""
    try:
        # Use service call to get today's daily forecast from OWM
        forecast_data = service.call("weather", "get_forecasts", entity_id="weather.openweathermap", type="daily", blocking=True, return_response=True)

        if isinstance(forecast_data, dict) and "weather.openweathermap" in forecast_data:
            forecast = forecast_data["weather.openweathermap"].get("forecast", [])
            if isinstance(forecast, list) and len(forecast) >= 1:
                # First entry is today (index 0)
                today = forecast[0]

                tmax = 0
                tmin = 0
                try:
                    tmax = round(float(today.get("temperature", 0) or 0))
                    tmin = round(float(today.get("templow", 0) or 0))
                except Exception:
                    pass

                if tmax > 0:
                    # Condition
                    cond = today.get("condition", "unknown")
                    cond = cond.replace("partlycloudy", "partly cloudy").replace("clear-night", "clear").replace("_", " ").replace("-", " ")

                    # Sarcastic openers for today's forecast
                    TODAY_OPENERS = [
                        f"Brace yourself for {cond} conditions today",
                        f"Today's serving up {cond} weather",
                        f"We're stuck with {cond} conditions today",
                        f"Looks like we're in for {cond} weather",
                        f"Today's forecast? {cond.capitalize()}. Thrilling"
                    ]

                    # Build flowing narrative
                    parts = []
                    parts.append(random.choice(TODAY_OPENERS))

                    # Temperature range with sarcasm
                    if tmin > 0:
                        TEMP_PHRASES = [
                            f"with temps climbing to {tmax}°C and dropping to {tmin}°C",
                            f"hitting {tmax}°C before plummeting to {tmin}°C",
                            f"topping out at {tmax}°C, bottoming at {tmin}°C"
                        ]
                        parts.append(random.choice(TEMP_PHRASES))
                    else:
                        parts.append(f"with a high of {tmax}°C")

                    # Check for time-specific warnings from hourly
                    rain_time = _first_rain_time(hourly)
                    if rain_time:
                        RAIN_WARNINGS = [
                            f"Watch out for rain around {rain_time}",
                            f"Rain's rolling in around {rain_time}",
                            f"Expect wetness around {rain_time}"
                        ]
                        parts.append(random.choice(RAIN_WARNINGS))

                    # Check for extreme weather times
                    extreme_warnings = _find_extreme_weather_time(hourly)
                    for warning in extreme_warnings:
                        parts.append(warning)

                    return "**Today:** " + ", ".join(parts) + "."
    except Exception:
        pass
    return None

def _tomorrow_line_from_owm() -> str | None:
    """Get tomorrow's forecast from OpenWeatherMap with flowing narrative."""
    try:
        # Use service call to get forecasts from OWM integration
        forecast_data = service.call("weather", "get_forecasts", entity_id="weather.openweathermap", type="daily", blocking=True, return_response=True)

        # Extract forecast for weather.openweathermap
        if isinstance(forecast_data, dict) and "weather.openweathermap" in forecast_data:
            forecast = forecast_data["weather.openweathermap"].get("forecast", [])
            if isinstance(forecast, list) and len(forecast) >= 2:
                # Second entry is tomorrow (index 1)
                tmr = forecast[1]

                tmax = 0
                tmin = 0
                try:
                    tmax = round(float(tmr.get("temperature", 0) or 0))
                    tmin = round(float(tmr.get("templow", 0) or 0))
                except Exception:
                    pass

                if tmax > 0:
                    # Condition (format it nicely)
                    cond = tmr.get("condition", "unknown")
                    cond = cond.replace("partlycloudy", "partly cloudy").replace("clear-night", "clear").replace("_", " ").replace("-", " ")

                    # Sarcastic openers for tomorrow
                    TOMORROW_OPENERS = [
                        f"Tomorrow's bringing {cond} skies",
                        f"Brace for {cond} weather tomorrow",
                        f"Tomorrow? More {cond} nonsense",
                        f"Get ready for {cond} conditions tomorrow",
                        f"Tomorrow's gift to you: {cond} weather"
                    ]

                    # Build flowing narrative
                    parts = []
                    parts.append(random.choice(TOMORROW_OPENERS))

                    # Temperature range with variety
                    if tmin > 0:
                        TEMP_PHRASES = [
                            f"with highs around {tmax}°C and lows near {tmin}°C",
                            f"hitting {tmax}°C, dipping to {tmin}°C",
                            f"climbing to {tmax}°C, falling to {tmin}°C"
                        ]
                        parts.append(random.choice(TEMP_PHRASES))
                    else:
                        parts.append(f"with temps reaching {tmax}°C")

                    # Precipitation with sarcasm
                    precip = 0
                    try:
                        precip = round(float(tmr.get("precipitation", 0) or 0), 1)
                    except Exception:
                        pass

                    if precip > 0:
                        PRECIP_PHRASES = [
                            f"Expecting about {precip}mm of rain. Joy",
                            f"You'll get {precip}mm of rain. Lucky you",
                            f"Around {precip}mm of precipitation. Lovely"
                        ]
                        parts.append(random.choice(PRECIP_PHRASES))

                    return "**Tomorrow:** " + ", ".join(parts) + "."
    except Exception:
        pass
    return None

def _find_condition_change(hourly: list) -> str | None:
    """Find when weather conditions will change significantly in the next few hours."""
    try:
        # Get current condition from sensor
        curr_cond_raw = (state.get("sensor.openweathermap_weather") or "").strip().lower()
        curr_clouds = _get_state_float("sensor.openweathermap_cloud_coverage", 0.0)

        # Determine current condition category
        if "clear" in curr_cond_raw or "sun" in curr_cond_raw:
            curr_cond = "clear"
        elif "rain" in curr_cond_raw or "drizzle" in curr_cond_raw:
            curr_cond = "rainy"
        elif "snow" in curr_cond_raw:
            curr_cond = "snowy"
        elif curr_clouds < 30:
            curr_cond = "mostly clear"
        elif curr_clouds < 70:
            curr_cond = "partly cloudy"
        else:
            curr_cond = "overcast"

        # Check next 6 hours for significant weather changes
        for i, h in enumerate(hourly[:6]):
            try:
                dt = int(h.get("dt", 0) or 0)
                hour_num = datetime.fromtimestamp(dt).hour
                time_word = H_WORD.get(hour_num, str(hour_num))

                # Check for rain/snow first (most important)
                weather_list = h.get("weather", [])
                has_rain = False
                has_snow = False
                new_desc = ""

                if isinstance(weather_list, list) and len(weather_list) > 0:
                    main = weather_list[0].get("main", "").lower()
                    desc = weather_list[0].get("description", "").lower()

                    if "rain" in main or "rain" in desc:
                        has_rain = True
                        new_desc = "rainy"
                    elif "snow" in main or "snow" in desc:
                        has_snow = True
                        new_desc = "snowy"

                # Check cloud changes
                clouds = int(h.get("clouds", 0) or 0)
                if not has_rain and not has_snow:
                    if clouds < 30:
                        new_desc = "mostly clear"
                    elif clouds < 70:
                        new_desc = "partly cloudy"
                    else:
                        new_desc = "overcast"

                # Detect significant changes with sarcasm
                if has_rain and "rain" not in curr_cond:
                    RAIN_CHANGE = [
                        f"Expect rain rolling in around {time_word}. Fantastic.",
                        f"Rain's coming at {time_word}. Better find that umbrella.",
                        f"Heads up - rain at {time_word}. Joy.",
                        f"Weather turns rainy around {time_word}. Pack accordingly."
                    ]
                    return random.choice(RAIN_CHANGE)
                elif has_snow and "snow" not in curr_cond:
                    SNOW_CHANGE = [
                        f"Snow's arriving around {time_word}. Lovely.",
                        f"Expect snow at {time_word}. Break out the shovel.",
                        f"Snow incoming at {time_word}. Winter wonderland awaits.",
                        f"Weather turns snowy around {time_word}. Brilliant."
                    ]
                    return random.choice(SNOW_CHANGE)
                elif new_desc == "clear" and curr_cond != "clear":
                    CLEAR_CHANGE = [
                        f"Clearing up around {time_word}. Miracles do happen.",
                        f"Skies clearing at {time_word}. About time.",
                        f"Expect clearer skies around {time_word}. Enjoy it while it lasts.",
                        f"Weather improves at {time_word}. Don't get used to it."
                    ]
                    return random.choice(CLEAR_CHANGE)
                elif new_desc == "overcast" and curr_cond in ["clear", "mostly clear"]:
                    CLOUD_CHANGE = [
                        f"Clouding over around {time_word}. Naturally.",
                        f"Skies turning gray at {time_word}. Back to normal.",
                        f"Expect overcast conditions at {time_word}. Of course.",
                        f"Weather gets grim around {time_word}. Typical."
                    ]
                    return random.choice(CLOUD_CHANGE)

            except Exception:
                continue
        return None
    except Exception:
        return None

def _find_extreme_weather_time(hourly: list) -> list[str]:
    """Find when extreme weather will occur and return timed warnings."""
    warnings = []
    try:
        # Check for heavy rain with time
        for h in hourly[:12]:
            try:
                rain = h.get("rain", {})
                amt = float(rain.get("1h", 0) or 0)
                if amt > 3:
                    dt = int(h.get("dt", 0) or 0)
                    hour_num = datetime.fromtimestamp(dt).hour
                    time_word = H_WORD.get(hour_num)
                    warnings.append(f"⛈️ Heavy rain expected around {time_word}")
                    break
            except Exception:
                continue

        # Check for snow with time
        for h in hourly[:12]:
            try:
                snow = h.get("snow", {})
                amt = float(snow.get("1h", 0) or 0)
                if amt > 0.5:
                    dt = int(h.get("dt", 0) or 0)
                    hour_num = datetime.fromtimestamp(dt).hour
                    time_word = H_WORD.get(hour_num)
                    warnings.append(f"🌨️ Snow expected around {time_word}")
                    break
            except Exception:
                continue

        # Check for strong winds with time
        for h in hourly[:12]:
            try:
                wind = float(h.get("wind_speed", 0) or 0)
                if wind > 15:
                    dt = int(h.get("dt", 0) or 0)
                    hour_num = datetime.fromtimestamp(dt).hour
                    time_word = H_WORD.get(hour_num)
                    warnings.append(f"💨 Strong winds expected around {time_word} ({round(wind)} m/s)")
                    break
            except Exception:
                continue

    except Exception:
        pass
    return warnings

def _line1() -> str:
    """Generate greeting - either day-of-week or complex time-based with flowing temperature."""
    tod = (state.get("sensor.time_of_day_greeting") or "").strip().lower()

    # Get current temperature
    temp = round(_get_state_float("sensor.openweathermap_temperature", 0.0))

    # Get day of week (0=Monday, 6=Sunday)
    weekday = datetime.now().weekday()

    # Sarcastic day-of-week phrases (no temp)
    DAY_PHRASES = {
        0: [  # Monday
            "Another magnificent Monday. Can you feel the excitement?",
            "Monday's here, ready to crush your soul again.",
            "Welcome to Monday's special brand of misery.",
            "It's Monday and the week is already laughing at you.",
            "Monday morning. Deep breaths. You can survive this."
        ],
        1: [  # Tuesday
            "Tuesday. Still four endless days until freedom.",
            "Only Tuesday. The struggle is real and long.",
            "Tuesday's here offering continued disappointment.",
            "It's Tuesday and the weekend is a distant dream.",
            "Tuesday already. Hang in there, I guess."
        ],
        2: [  # Wednesday
            "Hump day! Halfway through this weekly nonsense.",
            "Wednesday - you're in the middle of your suffering.",
            "Midweek Wednesday brings a glimmer of hope. Maybe.",
            "It's Wednesday and you're somehow still standing.",
            "Wednesday! The coast is finally in sight."
        ],
        3: [  # Thursday
            "Thursday - almost escaped this week's clutches.",
            "It's Thursday and the weekend is so close you can taste it.",
            "Thursday's here. One more day. You can do this.",
            "Nearly there - Thursday and counting down.",
            "Thursday already! Hold on just a bit longer."
        ],
        4: [  # Friday
            "Thank Christ it's Friday! Sweet freedom awaits.",
            "Friday - you survived another hellish week!",
            "It's Friday and the universe finally gives you a break.",
            "Friday vibes! The weekend has blessed us.",
            "Friday! You actually made it. Well done."
        ],
        5: [  # Saturday
            "Saturday - do absolutely nothing if you want.",
            "It's Saturday and nobody can tell you what to do.",
            "Happy Saturday! Pure, unscheduled bliss.",
            "Weekend Saturday. Zero obligations. Perfection.",
            "Saturday! Enjoy this freedom while it lasts."
        ],
        6: [  # Sunday
            "Sunday - enjoy it before Monday ruins everything.",
            "It's Sunday and Monday is lurking around the corner.",
            "Sunday funday, or dread day. Your choice.",
            "Happy Sunday! Make it count before reality returns.",
            "Sunday. Recharge now for the week ahead."
        ]
    }

    # Complex greetings with temperature flowing naturally
    GREETS = {
        "morning": [
            f"Morning arrives with {temp}°C of possibilities and false hope.",
            f"Rise and shine! Or don't, it's only {temp}°C out there anyway.",
            f"Good morning! Time to pretend you're excited about {temp}°C.",
            f"Morning's here bringing {temp}°C - better make it count before noon ruins everything.",
            f"Wakey wakey! Responsibilities are waiting outside in {temp}°C weather.",
            f"The morning greets you with a crisp {temp}°C. How delightful."
        ],
        "afternoon": [
            f"Afternoon check-in: you're halfway through and it's {temp}°C out there.",
            f"Good afternoon! Still pushing that boulder uphill in {temp}°C conditions.",
            f"The afternoon delivers {temp}°C. Keep pretending you're productive.",
            f"Midday report: {temp}°C outside and you're doing... fine. Ish.",
            f"Afternoon's here with {temp}°C - stay focused or don't, nobody's really judging.",
            f"It's afternoon and {temp}°C is what the universe offers you right now."
        ],
        "evening": [
            f"Evening settles in at {temp}°C - time to unwind from today's chaos.",
            f"Good evening! You somehow survived another day and it's {temp}°C outside.",
            f"The evening brings {temp}°C. Reflect on what went wrong today.",
            f"Evening arrives with {temp}°C and another chance to disappoint yourself tomorrow.",
            f"Good evening! You've earned this rest in {temp}°C comfort.",
            f"It's evening now, {temp}°C out there while you decompress."
        ],
        "night": [
            f"Good night! Sleep well in this {temp}°C darkness.",
            f"The night is here at {temp}°C - sleep it off, tomorrow's waiting.",
            f"Night time settles at {temp}°C. Rest up for more of the same tomorrow.",
            f"It's late and {temp}°C outside. Tomorrow's a new beginning (unfortunately).",
            f"Sweet dreams! You'll need them after seeing it's {temp}°C out there.",
            f"Night falls at {temp}°C while you dream of better days ahead."
        ],
    }

    # 50% chance to include day-of-week phrase, 50% complex greeting
    if random.random() < 0.5:
        return random.choice(DAY_PHRASES[weekday])
    else:
        greet = random.choice(GREETS.get(tod, [f"Here's your weather update. It's {temp}°C outside."]))
        return f"{greet}"

def _line2() -> str:
    """Build current weather section with condition changes prominently featured."""
    # Get time of day
    tod = (state.get("sensor.time_of_day_greeting") or "").strip().lower()

    # Get OWM hourly data for forecasts
    owm = _get_attr("sensor.owm_hourly_forecast")
    hourly = owm.get("hourly", [])

    # Get current condition and emoji from sensor
    cond, cond_emoji = _get_current_condition_with_emoji(tod)

    # Build natural sentence
    pieces = []

    # Cynical condition openers - shorter since temp is in greeting
    CYNICAL_OPENERS = {
        "clear": [
            "Clear skies right now",
            "Surprisingly clear at the moment",
            "Clear outside for once",
            "Actually clear out there"
        ],
        "sunny": [
            "Bloody sunny right now",
            "Sun's out in full force",
            "Sunny outside. Ugh",
            "Sunshine blazing away"
        ],
        "partly cloudy": [
            "Half-cloudy, half-not situation",
            "Partly cloudy nonsense",
            "Can't decide: cloudy or clear",
            "Confused partly cloudy mess"
        ],
        "cloudy": [
            "Cloudy. Naturally",
            "Gray and cloudy as usual",
            "Clouds everywhere. Shocking",
            "Overcast and cloudy. Again"
        ],
        "overcast": [
            "Overcast as hell",
            "Proper grim and overcast",
            "Completely overcast. Classic",
            "Gray overcast skies. Finland"
        ]
    }

    # Find matching opener
    opener = f"{cond.capitalize()}"
    for key, phrases in CYNICAL_OPENERS.items():
        if key in cond:
            opener = random.choice(phrases)
            break

    # Show current condition with emoji
    pieces.append(f"{opener} {cond_emoji}")

    # Check if currently precipitating
    rain = _get_state_float("sensor.openweathermap_rain", 0.0)
    snow = _get_state_float("sensor.openweathermap_snow", 0.0)

    # Active precipitation
    if snow > 0:
        SNOW_COMPLAINTS = [
            " - and it's bloody snowing",
            " with snow falling. Brilliant",
            " and snowing. Fantastic",
            " plus snow. Joy"
        ]
        pieces.append(random.choice(SNOW_COMPLAINTS) + ".")
    elif rain > 0:
        RAIN_COMPLAINTS = [
            " - and it's pissing down",
            " with rain. Naturally",
            " and raining. Again",
            " plus rain. Lovely"
        ]
        pieces.append(random.choice(RAIN_COMPLAINTS) + ".")
    else:
        pieces.append(".")

    # PROMINENTLY feature condition changes in next few hours
    cond_change = _find_condition_change(hourly)
    if cond_change:
        pieces.append(cond_change)

    # Check for extreme weather with times
    extreme_warnings = _find_extreme_weather_time(hourly)
    for warning in extreme_warnings:
        pieces.append(warning + ".")

    # Rain forecast (only if NOT already mentioned in extreme weather)
    has_rain_warning = False
    for w in extreme_warnings:
        if "rain" in w.lower():
            has_rain_warning = True
            break
    if not has_rain_warning:
        pop = _pop_percent(hourly)
        rain_time_word = _first_rain_time(hourly)
        RAIN_FORECASTS = [
            "Brace yourself, rain at {time} ({pop}% chance)",
            "Rain's coming around {time}. Joy. ({pop}% chance)",
            "Expect rain at {time} because the universe hates us ({pop}% chance)",
            "Rain forecast for {time}. Pack the umbrella ({pop}% chance)"
        ]
        if pop > 40:
            if rain_time_word:
                pieces.append(random.choice(RAIN_FORECASTS).format(time=rain_time_word, pop=pop) + ".")
            elif pop > 60:
                pieces.append(f"Rain's probably coming later. {pop}% chance of wetness.")

    # UV reminder (morning only, sunny/clear)
    if tod == "morning" and ("clear" in cond or "sun" in cond):
        uv = _get_state_float("sensor.openweathermap_uv_index", 0.0)
        UV_WARNINGS = [
            "UV's bloody high — slap on some sunscreen",
            "High UV today. Don't be a hero, wear sunscreen",
            "UV levels are stupid high. Protect yourself",
            "The sun's out for revenge. Sunscreen up"
        ]
        if uv > 3:
            pieces.append(random.choice(UV_WARNINGS) + ".")

    # Current wind (only if notable)
    wind_kmh = _get_state_float("sensor.openweathermap_wind_speed", 0.0)
    wind_ms = wind_kmh / 3.6  # Convert km/h to m/s

    WIND_COMPLAINTS = [
        "Windy as hell at {wind} m/s",
        "It's blowing a gale out there ({wind} m/s)",
        "Proper windy — {wind} m/s of nonsense",
        "Wind's going mental at {wind} m/s"
    ]
    if wind_ms >= 9:
        pieces.append(random.choice(WIND_COMPLAINTS).format(wind=round(wind_ms)) + ".")

    # Extreme temperature warnings (all times of day)
    try:
        forecast_data = service.call("weather", "get_forecasts",
                                    entity_id="weather.openweathermap",
                                    type="daily", blocking=True, return_response=True)

        if isinstance(forecast_data, dict) and "weather.openweathermap" in forecast_data:
            forecast = forecast_data["weather.openweathermap"].get("forecast", [])
            if isinstance(forecast, list) and len(forecast) >= 1:
                today = forecast[0]
                high = round(float(today.get("temperature", 0) or 0))
                low = round(float(today.get("templow", 0) or 0))

                COLD_WARNINGS = [
                    "⚠️ It's going to be freezing cold — {temp}°C. Dress warm or die",
                    "⚠️ Stupidly cold low of {temp}°C. Layer up",
                    "⚠️ Dangerously cold at {temp}°C. Bundle up",
                    "⚠️ {temp}°C tonight. That's properly cold"
                ]
                HOT_WARNINGS = [
                    "⚠️ Gonna be roasting — {temp}°C. Stay hydrated",
                    "⚠️ Way too hot at {temp}°C. Find shade",
                    "⚠️ Scorching {temp}°C expected. Oof",
                    "⚠️ {temp}°C. That's properly hot"
                ]

                if low < -10:
                    pieces.append(random.choice(COLD_WARNINGS).format(temp=low) + ".")
                if high > 30:
                    pieces.append(random.choice(HOT_WARNINGS).format(temp=high) + ".")
    except Exception:
        pass

    # Join naturally
    result = " ".join(pieces)
    # Clean up double periods or spacing issues
    result = result.replace(". .", ".").replace("  ", " ")
    return result

def _build_message() -> str:
    greeting = _line1()
    weather = _line2()

    # Get time of day to decide whether to show forecast
    tod = (state.get("sensor.time_of_day_greeting") or "").strip().lower()

    # Get OWM hourly data for today's forecast
    owm = _get_attr("sensor.owm_hourly_forecast")
    hourly = owm.get("hourly", [])

    # Show today forecast only in morning, tomorrow only at night
    forecast = None
    if tod == "morning":
        forecast = _today_line_from_owm(hourly)
    elif tod == "night":
        forecast = _tomorrow_line_from_owm()

    # Build naturally: greeting, then weather in one paragraph
    # Forecast as separate paragraph if available

    # Try full message with forecast
    if forecast:
        msg = f"{greeting}\n\n{weather}\n\n{forecast}"
    else:
        msg = f"{greeting}\n\n{weather}"

    if len(msg) <= 255:
        return msg

    # If too long, try progressive shortening
    # 1. Keep first two sentences of weather
    weather_short = weather
    sentences = weather.split(". ")
    if len(sentences) > 2:
        weather_short = ". ".join(sentences[:2]) + "."
        if forecast:
            msg = f"{greeting}\n\n{weather_short}\n\n{forecast}"
        else:
            msg = f"{greeting}\n\n{weather_short}"

        if len(msg) <= 255:
            return msg

    # 2. Drop forecast
    msg = f"{greeting}\n\n{weather_short}"
    if len(msg) <= 255:
        return msg

    # 3. Keep only first sentence of weather
    first_sentence = weather.split(".")[0] + "."
    msg = f"{greeting}\n\n{first_sentence}"
    if len(msg) <= 255:
        return msg

    # Final fallback: truncate
    return (msg[:252] + "...")

@service("pyscript.full_dynamic_greeting_update")
def full_dynamic_greeting_update():
    """Build the two-line markdown and write into input_text.full_dynamic_greeting_md."""
    text = _build_message()
    service.call(
        "input_text", "set_value",
        entity_id="input_text.full_dynamic_greeting_md",
        value=text
    )
