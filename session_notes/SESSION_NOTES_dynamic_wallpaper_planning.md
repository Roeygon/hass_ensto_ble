# Session Notes: Dynamic Time & Weather-Based Wallpaper Planning

**Date:** 2025-10-04
**Status:** Planning Phase - Not Yet Implemented

## Goal

Create automatic wallpaper changes for the dashboard based on:
- **Time of day** (using existing `sensor.time_of_day_greeting`)
- **Weather conditions** (using weather sensors)

## Requirements

- **18 total images** covering combinations of:
  - **Times:** Morning, Afternoon, Evening, Night (4 times)
  - **Weather:** Clear, Cloudy, Rain, Snow, Fog (5 conditions)
  - Note: 4 × 5 = 20 combinations, but user has 18 images (need to clarify which combos are missing)

## Design Discussion

### Approach: Pyscript vs Automation

**✅ RECOMMENDED: Pyscript**
- Reuses existing time/weather logic from greeting card
- Single script handles all conditions cleanly
- Easy to debug and maintain
- Can update dashboard background via helper entity
- Consistent with existing greeting card implementation

**❌ NOT RECOMMENDED: Automation**
- Would require 18+ separate automations or very complex templates
- Harder to maintain
- Less flexible for condition mapping
- More prone to errors

### Image Storage Location

**✅ RECOMMENDED: `/config/www/wallpapers/`**
- Accessible via `/local/wallpapers/` URL in Home Assistant
- Well-organized and separate from other files
- Easy to backup
- Standard HA convention for static assets

**Proposed naming pattern:**
```
/config/www/wallpapers/
  morning_clear.jpg
  morning_cloudy.jpg
  morning_rain.jpg
  morning_snow.jpg
  morning_fog.jpg
  afternoon_clear.jpg
  afternoon_cloudy.jpg
  afternoon_rain.jpg
  afternoon_snow.jpg
  afternoon_fog.jpg
  evening_clear.jpg
  evening_cloudy.jpg
  evening_rain.jpg
  evening_snow.jpg
  evening_fog.jpg
  night_clear.jpg
  night_cloudy.jpg
  night_rain.jpg
  night_snow.jpg
  night_fog.jpg
```

## Proposed Implementation Plan

### Phase 1: Setup
1. Create `/config/www/wallpapers/` directory
2. Upload all 18 images with consistent naming
3. Create helper: `input_text.dashboard_background_url` to store current wallpaper path

### Phase 2: Pyscript Development
1. Create new pyscript service: `pyscript.update_dashboard_wallpaper`
2. Logic flow:
   - Get time of day from `sensor.time_of_day_greeting`
   - Get current weather condition from `sensor.owm_onecall_raw`
   - Map weather condition to one of 5 categories (Clear/Cloudy/Rain/Snow/Fog)
   - Construct image path: `/local/wallpapers/{time}_{condition}.jpg`
   - Update `input_text.dashboard_background_url` with path

### Phase 3: Dashboard Integration
1. Update dashboard configuration to use `card_mod`
2. Apply background from `input_text.dashboard_background_url`
3. Test across different times and weather conditions

### Phase 4: Automation Trigger
1. Create automation to call `pyscript.update_dashboard_wallpaper`:
   - When time of day changes
   - When weather condition changes
   - On Home Assistant restart

## Open Questions to Answer

Before implementation, need to clarify:

1. **Image inventory:**
   - Do you have all 18 images ready?
   - What's the actual naming pattern?
   - Which 2 combinations are missing (since 4×5=20 but you have 18)?

2. **Weather sensor:**
   - Use `sensor.owm_onecall_raw` current weather for conditions?
   - Or different sensor?

3. **Update frequency:**
   - Same schedule as greeting card?
   - Or separate trigger?

4. **Dashboard target:**
   - Which dashboard(s) need wallpaper?
   - Main dashboard: `/config/.storage/lovelace.dashboard_new`?
   - All dashboards?

5. **Weather condition mapping:**
   - How should OWM weather conditions map to your 5 categories?
   - Example: "partly cloudy" → Cloudy?
   - "Overcast" → Cloudy?
   - "Drizzle" → Rain?

## Weather Condition Mapping Ideas

Based on existing greeting card logic, we could map:

**Clear:**
- OWM: clear sky, few clouds (<20%)

**Cloudy:**
- OWM: partly cloudy, cloudy, overcast (20-100% clouds)

**Rain:**
- OWM: drizzle, rain, thunderstorm (weather_id 200-599)

**Snow:**
- OWM: snow, sleet (weather_id 600-699)

**Fog:**
- OWM: mist, fog, haze (weather_id 700-799)

## Related Files

- Existing greeting card: `/config/pyscript/full_dynamic_greeting.py`
- Main dashboard: `/config/.storage/lovelace.dashboard_new`
- Time sensor: `sensor.time_of_day_greeting` (morning/afternoon/evening/night)
- Weather data: `sensor.owm_onecall_raw`

## Next Steps

When ready to continue:
1. Answer open questions above
2. Create wallpaper directory structure
3. Implement pyscript for wallpaper logic
4. Update dashboard with card_mod background
5. Create automation trigger
6. Test and refine

## Notes

- This is a natural extension of the greeting card functionality
- Can potentially combine both scripts into one service that updates both greeting and wallpaper
- Consider performance: image loading shouldn't impact dashboard speed
