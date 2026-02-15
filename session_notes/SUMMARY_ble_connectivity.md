# Ensto BLE Connectivity - Session Summary

**Last Updated:** 2026-02-15
**Use this document to resume work on BLE connectivity issues in a new conversation.**

## System Overview

- **3 Ensto heaters**: Kitchen, Bedroom, Living Room (electric thermostats with BLE)
- **2 BLE proxies** (ESPHome configs in `/config/esphome/`):
  - `gl-s10.yaml` → GL-S10 (external antenna) - covers Kitchen & Living Room
  - `bluetooth-proxy.yaml` → Bedroom ESP32 - 10cm from Bedroom heater
- **1 internal adapter**: hci0 (80:38:FB:10:60:F2) - Home Assistant host Bluetooth (EXCLUDED)

## Major Refactoring (2026-02-08)

### BLE Traffic Reduction (~80-90% reduction)

1. **SCAN_INTERVAL: 30s → 120s** (`const.py`)
   - Reduces baseline polling from 150 reads/min to 37 reads/min
   - Most thermostat values don't change rapidly

2. **Calibration Automations: Controllable via Toggle**
   - Added `input_boolean.enable_heater_calibration` (default: OFF)
   - Changed frequency from 15 min to 30 min when enabled
   - Eliminates 12 BLE writes/hour when disabled

3. **Boost Control: Timer → Event-Driven**
   - Removed `time_pattern: /10` (every 10 min) trigger
   - Now triggers only on:
     - Desired temp changes (user adjusts slider)
     - Room temp changes (and stays changed for 2 min)
   - Added condition to only run if action needed
   - Eliminates up to 36 unnecessary BLE writes/hour

4. **Calendar Programming: DISABLED**
   - Was causing 126 BLE writes on every startup
   - Replaced with smart scheduling automation (see below)

### New Smart Scheduling System

**Instead of programming Ensto's internal calendar (126 BLE writes), we now:**
- Store "base" temperatures in `input_number.{room}_base_temp`
- Automation adjusts `input_number.{room}_desired_temp` based on:
  - Time of day (work hours, night hours)
  - `binary_sensor.workday_sensor` state
- Existing boost control reacts to temperature changes
- **Zero BLE writes for scheduling!**

**New Helpers:**
- `input_number.livingroom_base_temp` (default: 22°C)
- `input_number.bedroom_base_temp` (default: 20°C)
- `input_number.kitchen_base_temp` (default: 21°C)
- `input_boolean.enable_heater_calibration` (default: OFF)

**Automation:** `smart_temp_schedule`
- Triggers: hourly, workday sensor change, base temp change, HA start, vacation mode OFF
- Conditions:
  - `input_boolean.enable_smart_scheduling` is ON
  - `input_boolean.vacation_mode` is OFF
- Calculates reduction based on night/work hours
- Updates all room desired temps
- **Vacation integration**: When `vacation_mode` is ON, smart scheduling is disabled

## Issues & Solutions

### 1. Weak Ensto BLE Signal (CONFIRMED Hardware Limitation)
- **Diagnosed 2026-02-07**: Ensto devices are **35 dB weaker** than other BLE devices
- Average Ensto RSSI: -86.2 dBm vs Other BLE: -51.7 dBm
- **Mitigation**: Place proxies as close as possible

### 2. Smart Proxy Selection → FIXED
- `_select_best_proxy_device()` picks best RSSI
- Excluded proxy list - hci0 only used as last resort

### 3. AuthenticationFailed on Proxy Switch → FIXED (2026-02-08)
- **Problem**: Switching from hci0 to ESP32 proxy caused "AuthenticationFailed"
- **Root cause**: BLE bonding is per-adapter; switching adapters loses pairing
- **Solutions implemented**:
  - Only force-switch if ESP32 has BETTER signal (improvement >= 0)
  - Track failed adapters with 10-minute cooldown
  - Skip recently failed adapters in proxy selection

### 4. Format String Error → FIXED (2026-02-08)
- **Problem**: `unsupported format string passed to NoneType.__format__`
- **Root cause**: `{downtime_seconds:.1f}` when downtime_seconds was None
- **Fix**: Changed to `{(downtime_seconds or 0):.1f}`

## Configuration Constants

In `ensto_thermostat_manager.py`:
```python
MIN_RSSI_THRESHOLD = -80  # dBm - below this, connections unstable
MIN_RSSI_IMPROVEMENT_FOR_RECONNECT = 10  # dB improvement needed to force switch
RECONNECT_COOLDOWN_SECONDS = 300  # 5 minutes between reconnect attempts
EXCLUDED_PROXY_PATTERNS = ["hci0", "hci1", "hci2"]  # Internal BT adapters
BLE_DIAG_LOG_PATH = "/config/logs/ensto_ble_diagnostics.log"
REDIRECT_ERRORS_TO_DIAG_LOG = True  # Keep HA log clean
```

In `const.py`:
```python
SCAN_INTERVAL = timedelta(seconds=120)  # Changed from 30s
```

## Diagnostic Commands

```bash
# View recent BLE diagnostic log
tail -100 /config/logs/ensto_ble_diagnostics.log

# Check proxy selection
grep "PROXY_SELECT" /config/logs/ensto_ble_diagnostics.log | tail -20

# Check disconnections
grep "DISCONNECT" /config/logs/ensto_ble_diagnostics.log | tail -20

# Check AuthenticationFailed tracking
grep "AUTH_FAILED" /config/logs/ensto_ble_diagnostics.log | tail -20
```

## Helper Summary

| Helper | Purpose | Default |
|--------|---------|---------|
| `input_boolean.enable_heater_calibration` | Toggle calibration automations | OFF |
| `input_boolean.enable_smart_scheduling` | Toggle smart temp scheduling | ON |
| `input_boolean.vacation_mode` | Disables smart scheduling when ON | OFF |
| `input_number.{room}_base_temp` | Normal desired temp when home | varies |
| `input_number.{room}_desired_temp` | Effective temp (adjusted by automation) | varies |
| `input_number.workday_temp_reduction` | How much to reduce during work | 2.5°C |
| `input_number.night_temp_reduction` | How much to reduce at night | 1.5°C |

## ESPHome Bluetooth Proxy Improvements (2026-02-14)

### Problem Diagnosed
- ESP32 proxies were going offline and not recovering
- All connections falling back to internal `hci0` adapter with weak signal
- Authentication errors due to weak/unstable connections

### Proxy Configuration

| Device | File | Location |
|--------|------|----------|
| Bedroom ESP32 | `bluetooth-proxy.yaml` | 10cm from bedroom heater |
| GL-S10 | `gl-s10.yaml` | Living room (replaces old livingroom proxy) |

### Improvements Added to Both Configs

**Reliability:**
- `power_save_mode: none` - Disables WiFi power saving for stable BLE
- `api.reboot_timeout: 5min` - Auto-reboot if HA connection lost
- `wifi.reboot_timeout: 10min` - Auto-reboot if WiFi disconnected

**Diagnostic Sensors (entity_category: diagnostic):**
| Sensor | Purpose |
|--------|---------|
| WiFi Signal | Monitor signal strength to router |
| Uptime | Detect unexpected reboots |
| Free Memory | Detect memory leaks (ESP32 only) |
| IP Address | Network diagnostics |
| Connected SSID | Verify correct network |
| MAC Address | Identification |
| Status | Online/offline binary sensor |

**Recovery:**
| Button | Purpose |
|--------|---------|
| Restart | Remote restart without physical access |
| Factory Reset | Clear WiFi credentials (disabled by default) |

### GL-S10 Notes
- Uses **Ethernet** (not WiFi) - configured by package
- Uses official ESPHome bluetooth-proxies package
- External antenna provides better range than ESP32 dev boards
- Package URL: `https://github.com/esphome/bluetooth-proxies`

### Secrets Added
```yaml
bedroom_ota_password: "..."
livingroom_ota_password: "..."
```

### Expected Entities After Flash

**Bedroom BLE Proxy (`bedroom`):**
| Entity | Type | Description |
|--------|------|-------------|
| `sensor.bedroom_ble_proxy_wifi_signal` | dBm | WiFi signal strength |
| `sensor.bedroom_ble_proxy_uptime` | seconds | Time since last reboot |
| `sensor.bedroom_ble_proxy_free_memory` | bytes | Free heap memory |
| `text_sensor.bedroom_ble_proxy_ip_address` | text | Current IP |
| `text_sensor.bedroom_ble_proxy_connected_ssid` | text | WiFi network |
| `text_sensor.bedroom_ble_proxy_mac_address` | text | Device MAC |
| `text_sensor.bedroom_ble_proxy_esphome_version` | text | ESPHome version |
| `binary_sensor.bedroom_ble_proxy_status` | on/off | Online status |
| `button.bedroom_ble_proxy_restart` | button | Remote restart |
| `button.bedroom_ble_proxy_factory_reset` | button | Factory reset (disabled by default) |

**Living Room BLE Proxy (`gl-s10-14a9f4`):**
| Entity | Type | Description |
|--------|------|-------------|
| `sensor.living_room_ble_proxy_uptime` | seconds | Time since last reboot |
| `text_sensor.living_room_ble_proxy_esphome_version` | text | ESPHome version |
| `binary_sensor.living_room_ble_proxy_status` | on/off | Online status |
| `button.living_room_ble_proxy_restart` | button | Remote restart |

*Note: GL-S10 uses Ethernet (no WiFi sensors). Package may add additional entities.*

### Flash Instructions
1. Compile in ESPHome dashboard
2. GL-S10 uses Ethernet - ensure cable connected
3. After flash, check Developer Tools → States for new entities

## Session 2026-02-15: Stability Improvements

### 1. Vacation Time Read Optimization

**Problem:** `read_vacation_time()` was called on every update cycle, causing repeated "Characteristic not found" errors on devices that don't support the vacation characteristic. These errors were incorrectly triggering disconnect tracking.

**Solution:** Added conditional reading with `_vacation_supported` flag:
```python
async def read_vacation_time(self, force: bool = False) -> Optional[dict]:
    # Skip if we already know this device doesn't support vacation
    if self._vacation_supported is False and not force:
        return None  # Skip silently
```

- First read attempt: If "not found" error → sets `_vacation_supported = False`
- Subsequent reads: Skipped entirely (no BLE traffic, no errors)
- User actions (turn on/off vacation): Use `force=True` to override

**Files Modified:**
- `ensto_thermostat_manager.py`: Added `_vacation_supported` flag and `force` parameter
- `switch.py`: Updated vacation on/off to use `force=True`

**Known Issue:** Flag resets on integration reload. Future improvement: persist flag to storage or check active_mode before reading.

### 2. Proxy Health Monitor Automation

**New Automation:** `Bluetooth Proxy Health Monitor` (id: `bt_proxy_health_monitor`)

**Triggers:**
- Every 5 minutes (time_pattern)
- Proxy goes offline for 2+ minutes
- Heater proxy sensors show "hci0" for 3+ minutes

**Actions:**
- Offline proxy → Restart it via button.press
- Both online but heaters on hci0 → Reload Ensto BLE integration

**Entity Dependencies:**
- `binary_sensor.esp_ensto_bedroom_status`
- `binary_sensor.bluetooth_glinet_gl_s10_status`
- `button.esp_ensto_bedroom_restart`
- `button.bluetooth_glinet_gl_s10_restart`
- `sensor.*_heater_bluetooth_proxy`

### 3. ESPHome Watchdog Improvements

**Added to both proxy configs:**

```yaml
esphome:
  compile_process_limit: 4  # Parallel compilation

logger:
  level: DEBUG
  logs:
    component: INFO
    api: INFO
    wifi: INFO  # or ethernet for GL-S10
    esp32_ble_tracker: INFO

sensor:
  - platform: template
    name: "Free Memory"
    lambda: return heap_caps_get_free_size(MALLOC_CAP_INTERNAL);
    on_value_range:
      - below: 20000
        then:
          - button.press: restart_button  # Auto-restart on low memory

button:
  - platform: safe_mode
    name: "Safe Mode Boot"
```

**Features:**
- Memory monitoring with auto-restart when < 20KB free
- DEBUG logging for bluetooth_proxy (connection visibility)
- Safe mode boot button for recovery
- Parallel compilation (4 cores)

## Current Status (2026-02-15 13:30)

**Working:**
- All 3 heaters connecting via ESP32 proxies (bedroom, gl-s10)
- Proxy health monitoring automation active (with 30-min cooldown)
- ESPHome watchdog features enabled (memory monitoring, DEBUG logging)

**Connections:**
| Heater | Proxy | Typical RSSI |
|--------|-------|--------------|
| Bedroom | bedroom | -60 dBm |
| Living Room | gl-s10-14a9f4 | -67 dBm |
| Kitchen | gl-s10-14a9f4 | -75 dBm |

**Pending:**
- Vacation time errors still occur after integration reload (flag resets)
- Consider persisting `_vacation_supported` to storage

### 4. Health Monitor Loop Fix (2026-02-15)

**Problem:** The proxy health monitor automation caused a destructive reload loop:
```
hci0 detected → reload integration → connections drop → hci0 detected → reload → LOOP
```
This ran every 5 minutes for 8+ hours (03:00-11:30), causing:
- Constant "Unable to remove unknown service" warnings
- `self.client` becoming `None` (connections never stabilized)
- "Insufficient authorization" BLE bonding errors
- Heaters stuck on hci0 fallback

**Root Cause:** Automation was too aggressive with no cooldown between actions.

**Solution:**
| Before | After |
|--------|-------|
| Check every 5 min | Check every 15 min |
| No cooldown | 30-minute cooldown between runs |
| Reload immediately | Restart proxies first, wait 60s, then reload |
| Proxy offline 2 min trigger | Proxy offline 5 min trigger |

**Key Code Change (automations.yaml):**
```yaml
conditions:
  # COOLDOWN: Only run if last triggered > 30 minutes ago
  - condition: template
    value_template: >
      {{ state_attr('automation.bluetooth_proxy_health_monitor', 'last_triggered') is none or
         (now() - state_attr('automation.bluetooth_proxy_health_monitor', 'last_triggered')).total_seconds() > 1800 }}
```

**Lesson Learned:** Auto-recovery automations need cooldowns to prevent cascade failures. Always give the system time to stabilize before retrying

## Files Modified

- `/config/custom_components/hass_ensto_ble/const.py` - SCAN_INTERVAL
- `/config/custom_components/hass_ensto_ble/ensto_thermostat_manager.py` - All BLE fixes, vacation flag
- `/config/custom_components/hass_ensto_ble/switch.py` - Vacation force=True
- `/config/configuration.yaml` - New helpers
- `/config/automations.yaml` - Calibration toggle, boost event-driven, smart schedule, **proxy health monitor**
- `/config/esphome/bluetooth-proxy.yaml` - Diagnostics, auto-reboot, memory monitor, DEBUG logging
- `/config/esphome/gl-s10.yaml` - Diagnostics, memory monitor, DEBUG logging
- `/config/esphome/secrets.yaml` - Added OTA passwords
