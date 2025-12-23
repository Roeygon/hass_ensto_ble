# Session Notes: Greeting Card & Weather Forecast Improvements

**Date:** 2025-10-04 (Updated: 2025-10-07, 2025-10-10)

## Problem Statement

1. **Inconsistent forecasts** across 3 different weather cards in the dashboard
   - Greeting card showed "sunny" while other cards showed "cloudy"
   - Different data sources: OpenWeatherMap vs Met.no

2. **Incorrect forecast timing**
   - Tomorrow's forecast was showing during the day (should only show at night)
   - No today's forecast in the morning
   - Missing time-specific warnings in forecast section

3. **Forecast style**
   - Forecast text was too "dry" and not flowing naturally
   - Wanted more conversational, flowing narrative

## Changes Made

### Update 2025-10-10: Restructured Greeting with Natural Temperature Flow & Enhanced Weather Changes

#### Key Changes:
1. **Separated greeting from temperature** - Temperature now flows naturally in complex greetings
2. **Enhanced weather change detection** - Scans next 6 hours (was 12) with sarcastic predictions
3. **Simplified weather section** - Focuses on conditions and upcoming changes
4. **50/50 split** - Day-of-week phrases OR complex time-based greetings (removed motivational)

#### Greeting Structure (`_line1()` function, lines 359-463)

**Two types of greetings (50% each):**

**Type 1: Day-of-Week Sarcasm** (no temperature)
- Monday: "Monday's here, ready to crush your soul again."
- Tuesday: "Tuesday. Still four endless days until freedom."
- Wednesday: "Hump day! Halfway through this weekly nonsense."
- Thursday: "Thursday - almost escaped this week's clutches."
- Friday: "Thank Christ it's Friday! Sweet freedom awaits."
- Saturday: "Saturday - do absolutely nothing if you want."
- Sunday: "Sunday - enjoy it before Monday ruins everything."

**Type 2: Complex Time-Based Greetings** (temperature flows naturally)
- Morning: "Morning arrives with 5°C of possibilities and false hope."
- Afternoon: "Good afternoon! Still pushing that boulder uphill in 8°C conditions."
- Evening: "Evening settles in at 3°C - time to unwind from today's chaos."
- Night: "Night falls at 2°C while you dream of better days ahead."

**Key improvement:** Temperature integrated naturally into sentence flow instead of being "stuck" in the middle.

#### Weather Section (`_line2()` function, lines 465-540+)

**Shortened and focused:**
- Current condition with emoji
- Active precipitation (if any)
- **Prominent weather changes in next 6 hours** (if any)
- Other warnings (extreme weather, wind, etc.)

**Example:**
```
Cloudy. Naturally ☁️. Rain's coming at three. Better find that umbrella.
```

#### Enhanced Weather Change Detection (`_find_condition_change()`, lines 215-308)

**Major improvements:**
- Reduced scan window from 12 hours to **6 hours** (more relevant)
- Priority detection: **Rain > Snow > Clearing > Clouding**
- Better condition categorization
- Multiple sarcastic variants for each change type

**Change predictions:**
- Rain coming: "Expect rain rolling in around three. Fantastic."
- Snow coming: "Snow's arriving around five. Lovely."
- Clearing up: "Clearing up around two. Miracles do happen."
- Clouding over: "Clouding over around four. Naturally."

#### Example Full Messages:

**Example 1: Monday, Cloudy, Rain Later**
```
Monday's here, ready to crush your soul again.

Gray and cloudy as usual ☁️. Rain's coming at three. Better find that umbrella.
```

**Example 2: Thursday Afternoon, Clear, Clouding Later**
```
Good afternoon! Still pushing that boulder uphill in 8°C conditions.

Surprisingly clear at the moment ☀️. Clouding over around five. Back to normal.
```

**Example 3: Saturday Morning with Day Phrase**
```
Saturday - do absolutely nothing if you want.

Bloody sunny right now ☀️. No major changes expected.
```

### Update 2025-10-07: Enhanced Greetings & Increased Sarcasm

#### New Feature: Day-of-Week Awareness in Greetings (lines 262-351)
- Added `_line1()` function enhancement with day-of-week detection
- 50% chance to show day-specific greeting instead of generic time-of-day greeting
- Day-specific phrases:
  - **Monday**: Cynical ("It's Monday again. Here we go.", "Monday's here. Unfortunately.")
  - **Tuesday**: Struggling ("It's only Tuesday. Hang in there.", "Tuesday. Four more days to go.")
  - **Wednesday**: Mid-week ("Hump day! Downhill from here.", "It's Wednesday. Coast is in sight.")
  - **Thursday**: Encouraging ("It's Thursday already - hold on a bit longer.", "Nearly there - it's Thursday.")
  - **Friday**: Celebratory ("Thank god it's Friday!", "Friday! You survived another week.")
  - **Saturday**: Relaxed ("Happy Saturday! Enjoy the freedom.", "It's Saturday. Do whatever you want.")
  - **Sunday**: Calm ("Sunday funday! Or lazy day. Your choice.", "It's Sunday. Recharge for the week.")

#### Enhanced Sarcasm in Forecast Sections
- **Today's forecast** (`_today_line_from_owm()`, lines 76-143):
  - Added sarcastic openers: "Brace yourself for cloudy conditions today", "Today's forecast? Cloudy. Thrilling"
  - Varied temperature phrases: "hitting 9°C before plummeting to 4°C", "topping out at 9°C, bottoming at 4°C"
  - Rain warnings with variety: "Rain's rolling in around five", "Expect wetness around noon"

- **Tomorrow's forecast** (`_tomorrow_line_from_owm()`, lines 145-213):
  - Sarcastic openers: "Tomorrow? More cloudy nonsense", "Tomorrow's gift to you: rainy weather"
  - Varied temperature phrases: "hitting 9°C, dipping to 4°C", "climbing to 9°C, falling to 4°C"
  - Precipitation with sarcasm: "Expecting about 5mm of rain. Joy", "You'll get 3mm of rain. Lucky you"

### Original Changes (2025-10-04)

### 1. Script: `/config/pyscript/full_dynamic_greeting.py`

#### New Function: `_today_line_from_owm()` (lines 75-123)
- Gets today's daily forecast from OpenWeatherMap
- Builds flowing narrative: "Looks like we're in for cloudy conditions, with temps climbing to 9°C..."
- Integrates time-specific warnings from hourly data (rain times, extreme weather)
- Only called during morning time period

#### Updated Function: `_tomorrow_line_from_owm()` (lines 125-174)
- Changed from "dry" format to flowing narrative
- Old: "Tomorrow: cloudy with highs of 9°C and lows of 4°C."
- New: "Tomorrow's bringing cloudy skies, with highs around 9°C and lows near 4°C"
- Now correctly fetches index [1] from forecast array (was fetching [0] which is today)
- Only called during night time period

#### Updated Function: `_build_message()` (lines 486-542)
- Added time-of-day logic:
  - **Morning**: Shows today's forecast with time warnings
  - **Afternoon/Evening**: Shows only current weather (no forecast)
  - **Night**: Shows tomorrow's forecast
- Maintains greeting + current weather at all times (always present)

### 2. Dashboard Cards Updated

All weather cards now use **OpenWeatherMap** as primary source for consistency:

#### `/config/.storage/lovelace` (line 21)
- Changed: `"entity": "weather.forecast_home"` → `"entity": "weather.openweathermap"`

#### `/config/.storage/lovelace.dashboard_new`
- **Clock-weather-card** (line 482): Changed to `"entity": "weather.openweathermap"`
- **Hourly forecast** (line 513): Changed to `"entity": "weather.openweathermap"`

## How It Works Now

### Message Structure by Time of Day

**Morning:**
```
[Greeting] [Current Weather]

**Today:** [Flowing forecast with time warnings]
```

**Afternoon/Evening:**
```
[Greeting] [Current Weather]
```

**Night:**
```
[Greeting] [Current Weather]

**Tomorrow:** [Flowing forecast]
```

### Current Weather Section (Always Present)
- Cynical/sarcastic condition description
- Active precipitation mentions
- Condition change predictions
- Extreme weather warnings with specific times
- Rain forecasts with percentages and times
- UV warnings (morning, sunny days)
- Wind warnings
- Extreme temperature alerts

### Forecast Section (Time-Dependent)
- More conversational and flowing
- Includes time-specific warnings pulled from hourly data
- Only appears when relevant (morning/night)

## Data Sources

- **Primary**: OpenWeatherMap (`weather.openweathermap`, `sensor.owm_onecall_raw`)
- **Fallback**: Met.no (`weather.forecast_home`) - removed from all cards
- All 3 dashboard weather cards now use same source for consistency

## Files Modified

1. `/config/pyscript/full_dynamic_greeting.py` - Main script logic
2. `/config/.storage/lovelace` - Home dashboard weather card
3. `/config/.storage/lovelace.dashboard_new` - Main dashboard (2 weather cards)

## Testing Notes

- Greeting card updates via service: `pyscript.full_dynamic_greeting_update`
- Entity updated: `input_text.full_dynamic_greeting_md`
- Max message length: 255 characters (with progressive shortening fallback)
- Time sensor used: `sensor.time_of_day_greeting`

## Summary of All Updates

### Current State (2025-10-10):
- **Line 1:** 50% day-of-week sarcasm OR 50% complex greeting with natural temperature flow
- **Line 2:** Current weather + prominent 6-hour weather change predictions
- **Weather changes:** Scans next 6 hours, prioritizes rain/snow, multiple sarcastic variants

### Benefits:
1. Temperature flows naturally in sentences (not stuck in middle)
2. Weather changes are more relevant (6 hours vs 12)
3. More actionable information with specific timing
4. Cleaner, more focused message structure
5. Maintains high entertainment value with sarcasm

## Rollback Instructions

If you want to revert the 2025-10-10 changes:

### To Revert to 2025-10-07 Version:
1. **Greeting (`_line1()`)**: Add temperature back to day-of-week phrases
   - Change from: "Monday's here, ready to crush your soul again."
   - Back to: "Monday's here at 5°C, ready to crush your soul again."

2. **Weather Changes (`_find_condition_change()`)**: Change scan window from 6 to 12 hours and simplify detection to cloud-only changes

3. **Weather Section (`_line2()`)**: Keep longer descriptions with temperature mentioned

If you want to revert the 2025-10-07 changes:

### To Remove Day-of-Week Greetings:
Replace the `_line1()` function (lines 262-351) with the original simpler version:
```python
def _line1() -> str:
    tod = (state.get("sensor.time_of_day_greeting") or "").strip().lower()
    GREETS = {
        "morning": [
            "Good morning! Today is full of possibilities.",
            "Rise and shine! Make today count.",
            "Morning! Embrace the day ahead.",
            "Good morning! Your best day starts now.",
            "Wake up and be awesome today!"
        ],
        "afternoon": [
            "Good afternoon! Keep pushing forward.",
            "Afternoon! You're doing great.",
            "Good afternoon! Stay focused and positive.",
            "Halfway through - you've got this!",
            "Afternoon vibes - keep the momentum going."
        ],
        "evening": [
            "Good evening! Time to unwind.",
            "Evening! You earned this rest.",
            "Good evening! Reflect on today's wins.",
            "Evening calm - tomorrow is another chance.",
            "Good evening! Relax and recharge."
        ],
        "night": [
            "Good night! Rest well, dream big.",
            "Late night - tomorrow's a new beginning.",
            "Night time! Sleep well and reset.",
            "Good night! Tomorrow brings new opportunities.",
            "Sweet dreams! You deserve the rest."
        ],
    }
    greet = random.choice(GREETS.get(tod, ["Here's your weather update."]))
    return f"{greet}"
```

### To Reduce Sarcasm in Forecasts:
Remove the `random.choice()` calls from:
- `_today_line_from_owm()` - Replace sarcastic openers with simple: `f"Looks like we're in for {cond} conditions"`
- `_tomorrow_line_from_owm()` - Replace sarcastic openers with: `f"Tomorrow's bringing {cond} skies"`
- Remove "Joy", "Lucky you", "Lovely" suffixes from precipitation warnings

## Future Considerations

- Monitor if OpenWeatherMap API remains consistent and available
- Could add even more day-of-week phrases for variety
- May want to adjust character limit if messages get truncated
- Consider adding precipitation probability to today's forecast
- Could add more sarcastic variations if user wants even more sass
