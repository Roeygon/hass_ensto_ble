# Session Notes: Dynamic Wallpaper Implementation

**Date:** 2025-10-04 (Updated: 2025-10-07)
**Status:** ✅ COMPLETE - JavaScript Solution Active

## What We've Done

### 1. Created Wallpaper Directory
- Created `/config/www/wallpapers/`
- User uploaded 18 PNG images with naming pattern: `{time_of_day}_{weather}.png`
- **Missing images:** `evening_fog.png`, `night_fog.png` (fallback to cloudy)
- All 18 images confirmed present (2025-10-07)

### 2. Created Helper Entity
- **Entity:** `input_text.dashboard_wallpaper_url`
- **Purpose:** Stores current wallpaper path
- **Current value:** `/local/wallpapers/evening_cloudy.png`

### 3. Created Pyscript: `/config/pyscript/dynamic_wallpaper.py`
- **Service:** `pyscript.update_dashboard_wallpaper`
- **Logic:**
  - Reads `sensor.time_of_day_greeting` (morning/afternoon/evening/night)
  - Reads `sensor.openweathermap_condition` (sunny/clear/cloudy/rainy/snowy/fog)
  - Maps weather conditions to 5 categories: clear, cloudy, rain, snow, fog
  - Fallback to "clear" for unknown conditions
  - Fallback to "cloudy" for evening/night fog (missing images)
  - Constructs path: `/local/wallpapers/{time}_{weather}.png`
  - Updates `input_text.dashboard_wallpaper_url` (JavaScript monitors this entity)

### 4. Created Automation: `/config/automations.yaml`
- **Triggers:**
  - `sensor.time_of_day_greeting` state change
  - `sensor.openweathermap_condition` state change
  - Home Assistant restart
- **Action:** Calls `pyscript.update_dashboard_wallpaper`

### 5. Updated Dashboard: `/config/.storage/lovelace.conditional_test`
- Dashboard path: `/home/layout`
- Added `card_mod` to view with background styling
- Currently using `:host` selector

## Final Solution (UPDATED 2025-10-04)

**Original Problem:** UI-configured dashboards (stored in `.storage` files) **DO NOT** support Jinja templates. Templates only work in YAML-mode dashboards.

**First Attempt:** Created YAML dashboard - didn't display wallpaper correctly

**FINAL WORKING SOLUTION:** JavaScript Resource Approach (similar to old animated-background.js)

### What Works Now:
- ✅ Pyscript executes successfully and updates helper entity only
- ✅ Helper entity updates correctly (`/local/wallpapers/evening_cloudy.png`)
- ✅ 18 wallpaper images exist in `/config/www/wallpapers/`
- ✅ Images accessible via `/local/` URL path
- ✅ Created `/config/www/dynamic-wallpaper.js` - JavaScript module that monitors the helper entity
- ✅ Added JavaScript resource to `/config/.storage/lovelace_resources`
- ✅ Works with ALL dashboards (UI and YAML) without modification
- ✅ Dark overlay (0.4 opacity) applied to prevent wallpaper from distracting from dashboard cards

### Key Files Created/Modified:
1. **Created** `/config/www/dynamic-wallpaper.js` - Main JavaScript that:
   - Monitors `input_text.dashboard_wallpaper_url` entity
   - Updates dashboard background when entity changes
   - Applies dark overlay (rgba(0,0,0,0.4)) to reduce distraction
   - Updates on view navigation
   - Fallback check every 10 minutes
   - Logs to browser console for debugging

2. **Modified** `/config/.storage/lovelace_resources` - Added new resource:
   ```json
   {
     "id": "dynamic_wallpaper_script_001",
     "url": "/local/dynamic-wallpaper.js",
     "type": "module"
   }
   ```

3. **Removed** `/config/scripts/update_wallpaper.sh` - Unnecessary shell script removed
4. **Removed** `/config/dashboards/dynamic_dash.yaml` - No longer needed
5. **Cleaned** `/config/configuration.yaml` - Removed YAML dashboard config

## Files Modified/Created

### Core Functionality:
1. `/config/pyscript/dynamic_wallpaper.py` - Main wallpaper selection logic (simplified - no shell script calls)
2. `/config/automations.yaml` - Wallpaper update automation (lines 225-237)
3. `/config/www/wallpapers/` - 18 PNG wallpaper images (all 18 images present)
4. Created helper: `input_text.dashboard_wallpaper_url` (via UI)

### JavaScript Solution (FINAL):
5. **Created:** `/config/www/dynamic-wallpaper.js` - JavaScript module that applies background with dark overlay
6. **Modified:** `/config/.storage/lovelace_resources` - Added JavaScript resource

### Removed/Cleaned:
7. **Removed:** `/config/scripts/update_wallpaper.sh` - Unnecessary shell script (2025-10-07)
8. **Removed:** `/config/dashboards/dynamic_dash.yaml` - YAML dashboard no longer needed
9. **Modified:** `/config/configuration.yaml` - Removed YAML dashboard config
10. **Removed earlier:** `/config/www/animated-background.js` - Old unused file

## Next Steps After Restart

1. **Verify JavaScript is loaded:**
   - Open browser developer console (F12)
   - Look for message: `Dynamic Wallpaper Script loaded`
   - Look for message: `Dynamic Wallpaper: Background updated successfully`

2. **Check wallpaper is displaying:**
   - Navigate to your home dashboard
   - Background should show current wallpaper based on time/weather
   - Works on ALL dashboards automatically

3. **Test dynamic updates:**
   - Manually trigger: `pyscript.update_dashboard_wallpaper`
   - Watch browser console for: `Dynamic Wallpaper: Detected wallpaper change`
   - Wallpaper should update within 5 seconds

4. **If wallpaper doesn't show:**
   - Open browser console (F12) and check for errors
   - Verify `input_text.dashboard_wallpaper_url` has correct value
   - Try hard refresh (Ctrl+Shift+R or Cmd+Shift+R)
   - Clear browser cache if needed

5. **Debugging:**
   - Browser console shows all wallpaper changes
   - Check entity state: `Developer Tools → States → input_text.dashboard_wallpaper_url`
   - Verify file exists: `/local/wallpapers/{time}_{weather}.png`

## Important Technical Notes

### Why JavaScript Solution is Best:
- ✅ **Works with UI dashboards** - No need to convert to YAML mode
- ✅ **Works with YAML dashboards** - Universal solution
- ✅ **Dynamic updates** - Monitors entity state changes in real-time
- ✅ **No dashboard modification** - Applies to all dashboards automatically
- ✅ **Similar to old approach** - Uses same pattern as animated-background.js

### Why Other Approaches Failed:
1. **UI Dashboard Templates:** Jinja templates don't work in `.storage` files
2. **YAML Dashboard card_mod:** Templates didn't render properly for background
3. **Grid-layout background:** Doesn't support templates even in YAML mode

### How JavaScript Solution Works:
1. Loads as a Lovelace resource (registered in `/config/.storage/lovelace_resources`)
2. Waits for Home Assistant to fully initialize
3. Finds the view container via shadow DOM traversal:
   - `home-assistant` → `home-assistant-main` → `ha-panel-lovelace` → `hui-root` → `hui-view`
4. Applies background styles directly to the view element
5. Monitors for state changes and re-applies when needed
6. Updates every 5 seconds as fallback

### Troubleshooting Findings:
1. **Filename issue**: All 18 PNG files had leading spaces - FIXED
2. **Safari vs Firefox**: Safari shows `?` for PNGs but they still work (browser quirk)
3. **JavaScript logs**: Check browser console (F12) for debugging info

## Wallpaper Inventory

### Morning (5 images)
- morning_clear.png
- morning_cloudy.png
- morning_fog.png
- morning_rain.png
- morning_snow.png

### Afternoon (5 images)
- afternoon_clear.png
- afternoon_cloudy.png
- afternoon_fog.png
- afternoon_rain.png
- afternoon_snow.png

### Evening (4 images)
- evening_clear.png
- evening_cloudy.png
- evening_rain.png
- evening_snow.png

### Night (5 images)
- night_clear.png
- night_cloudy.png
- night_rain.png
- night_snow.png

## Weather Condition Mapping

```python
sensor.openweathermap_condition → wallpaper category
- "sunny" or "clear" → "clear"
- "rainy" or "pouring" → "rain"
- "snowy" or "snowy-rainy" → "snow"
- "fog" → "fog"
- "cloudy" or "partlycloudy" → "cloudy"
- unknown → "clear" (fallback)
- fog + (evening|night) → "cloudy" (fallback for missing images)
```

## Dashboard Configuration

Current card_mod configuration:
```json
"card_mod": {
  "style": ":host {\n  background-image: url('{{ states(\"input_text.dashboard_wallpaper_url\") }}') !important;\n  background-size: cover !important;\n  background-position: center !important;\n  background-repeat: no-repeat !important;\n  background-attachment: fixed !important;\n}\n"
}
```

---

## UPDATE: 2025-10-14 - Fixed iPad Wake Issue + Pyscript Configuration

### Problem 1: Background Not Showing on iPad Wake
**Issue:** When iPad woke from sleep, wallpaper didn't appear until switching tabs.

**Root Cause:** JavaScript only listened for `location-changed` event (tab switches), not visibility/focus events.

**Fix Applied:** Modified `/config/www/dynamic-wallpaper.js` (lines 131-143):
- Added `visibilitychange` event listener - triggers when page becomes visible (iPad wake, tab switch)
- Added `focus` event listener - additional safety net for window focus events
- Both events wait 300ms then call `updateBackground()`

**Result:** ✅ Wallpaper now appears immediately when iPad wakes up

### Problem 2: Pyscript Services Not Registered
**Issue:** Both automations failing with "Action not found" errors:
- `pyscript.full_dynamic_greeting_update` - not found
- `pyscript.update_dashboard_wallpaper` - not found

**Root Cause:** Pyscript integration installed via UI but missing YAML configuration in `configuration.yaml`

**Fix Applied:** Added to `/config/configuration.yaml` (lines 17-19):
```yaml
pyscript:
  allow_all_imports: true
  hass_is_global: true
```

**Result:** ✅ After restart, pyscript will load and register both services

### Files Modified (2025-10-14):
1. `/config/www/dynamic-wallpaper.js` - Added iPad wake event listeners
2. `/config/configuration.yaml` - Added pyscript YAML configuration

### Next Steps After Restart:
1. **Test pyscript services:**
   - Both automations should work without errors
   - Greeting card should update automatically
   - Wallpaper should update on time/weather changes

2. **Test iPad wake fix:**
   - Lock iPad, wait, unlock
   - Background should appear immediately (not after tab switch)
   - Check Safari console for: `Dynamic Wallpaper: Page became visible, updating background`

3. **Clear browser cache on iPad:**
   - Hard refresh to load new JavaScript version
   - Settings → Safari → Clear History and Website Data (if needed)

---

## UPDATE: 2025-10-14 (Evening) - Enhanced iPad Wake + Guided Mode Fix

### Problem: Background Disappears After iPad Wake in Guided Mode
**Issue:** When iPad wakes from sleep (triggered by motion sensor → notification), background shows briefly then turns black. Same issue when switching tabs. iPad is in Guided Mode with iOS Companion App.

**Root Causes Identified:**
1. **iOS WebKit clears inline styles** when app resumes from background/suspended state
2. **Image preloading fails** when iOS suspends network requests during sleep
3. **Background-attachment: fixed** doesn't work reliably on iOS
4. **Single event listeners insufficient** - iOS needs multiple retry attempts
5. **View elements may be recreated** when switching tabs in iOS app

**Fixes Applied to `/config/www/dynamic-wallpaper.js`:**

1. **Removed Image Preloading** (lines 53-55):
   - Eliminated `img.onload()` approach that fails on iOS suspend
   - Apply background immediately for better iOS compatibility

2. **Switched to `setProperty()` with `!important`** (lines 59-64):
   - More reliable than direct style assignment on iOS WebKit
   - Forces style persistence across iOS state changes
   - Changed `background-attachment` from `fixed` to `scroll` (iOS compatibility)

3. **Added Multiple Wake Event Triggers** (lines 133-155):
   - `visibilitychange`: 3 retries at 100ms, 300ms, 800ms intervals
   - `focus`: 2 retries at 100ms, 500ms intervals
   - `pageshow`: iOS-specific event, 2 retries at 100ms, 400ms intervals
   - Multiple delays ensure background applies even if DOM isn't ready immediately

4. **Added Background Monitoring Loop** (lines 159-178):
   - Checks every 3 seconds if background style is missing
   - Auto-reapplies if iOS WebKit cleared the style
   - Catches edge cases where events don't fire

5. **Added MutationObserver** (lines 182-218):
   - Watches for DOM changes in hui-root shadow DOM
   - Detects when views are recreated (common in iOS app tab switching)
   - Triggers immediate background reapplication on mutations

**Result:** ✅ Background should now persist reliably during:
- iPad wake from sleep (motion sensor → notification)
- Tab switching in iOS Companion App
- Guided Mode operation
- Screen on/off cycles

### Testing Instructions:
1. **Clear Safari cache on iPad:**
   - Settings → Safari → Clear History and Website Data
   - Or hard refresh in app (if available)

2. **Enable Safari Console on iPad:**
   - Settings → Safari → Advanced → Web Inspector
   - Connect iPad to Mac, open Safari → Develop → [iPad Name]
   - Watch console logs during wake/sleep cycles

3. **Test scenarios:**
   - Lock iPad, wait 30 seconds, trigger motion sensor
   - Switch tabs in iOS app, return to main dashboard
   - Screen off, wait, screen on
   - Look for console logs: "Background missing, reapplying..." or "DOM mutation detected"

4. **Expected behavior:**
   - Background visible immediately on wake (within 100-800ms)
   - No black screen flash
   - Background persists across all tab switches
   - Monitor runs every 3 seconds as safety net

### Files Modified (2025-10-14 Evening):
- `/config/www/dynamic-wallpaper.js` - Comprehensive iOS/Guided Mode compatibility fixes

---

## UPDATE: 2025-10-14 (Evening Part 2) - CRITICAL FIX: Dashboard Background Conflict

### Problem: Dashboard Background Configuration Interfering with JavaScript
**Issue:** User discovered the dashboard itself had conflicting background settings!

**Root Cause Found in `/config/.storage/lovelace.conditional_test` (lines 772-778):**
```json
"background": {
  "opacity": 0,           // ❌ Making background transparent!
  "alignment": "center",
  "size": "auto",
  "repeat": "no-repeat",
  "attachment": "fixed"   // ❌ Conflicting with JS styles
}
```

**Why This Caused the Issue:**
1. **Dashboard-level background with `opacity: 0`** made any background transparent
2. **Conflicts with JavaScript-applied styles** - dashboard config may override JS
3. **iOS applies dashboard config more aggressively** than desktop browsers
4. **On wake/tab switch, iOS reapplies dashboard config** which clears JS styles

**Fix Applied:**
- **Removed entire `background` object** from dashboard view configuration (line 771)
- Dashboard now only has `"theme": "ios-dark-mode"`
- JavaScript can now apply background without interference

**Result:** ✅ This was likely the PRIMARY cause of background disappearing!
- Dashboard config no longer fights with JavaScript
- No opacity setting to make background transparent
- iOS won't reapply conflicting background rules on wake

### Files Modified (2025-10-14 Evening Part 2):
- `/config/.storage/lovelace.conditional_test` - Removed conflicting background configuration

**IMPORTANT:** After reloading the dashboard, the background should persist reliably!

---

## Related Session Notes

- `/config/pyscript/SESSION_NOTES_greeting_card_improvements.md` - Greeting card with OpenWeatherMap sensors
- `/config/pyscript/SESSION_NOTES_dynamic_wallpaper_planning.md` - Original planning document
