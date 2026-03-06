# BLE Bond Recovery — Session Notes 2026-03-06

## Summary

Continued from 2026-03-05 evening session. Investigated bond corruption that
caused 82 disconnects for Kitchen and 366 disconnects for Living Room overnight.
Fixed two bugs in the auto-unpair mechanism. By end of session all heaters were
connected and reading successfully.

---

## Current Device State (end of session ~17:00 local)

| Heater | MAC | Status | Notes |
|--------|-----|--------|-------|
| Kitchen | 50:32:5F:46:7E:1D | CONNECTED | Via hci0, -127 dBm (stale RSSI post-restart) |
| Living Room | 34:25:B4:6E:38:8C | CONNECTED | Via preferred proxy (no warning logs) |
| Bedroom | 0C:43:14:44:01:FB | CONNECTED | Via preferred proxy (no warning logs) |

All three sensors reading live data as of 16:57 EET.

---

## Overnight Loop Analysis (before this session)

- Kitchen: 82 disconnects, alternating hci0 and gl-s10, ALL "Insufficient authorization"
- Living Room: 366 disconnects, alternating hci0 and gl-s10, ALL "Insufficient authorization"
- Root cause: Both hci0 AND gl-s10 had stale bonds for Kitchen and Living Room
  - Sync button was pressed last night, clearing heater bonds
  - hci0 and gl-s10 each retained their OLD bonds → both caused bond mismatch
- The auto-unpair (BOND_CORRUPT detection) fired repeatedly but ALWAYS failed with error 22

---

## Bugs Fixed This Session

### Bug 4 — auto-unpair race condition causes error 22

**Problem:**
`_auto_unpair_on_auth_error` ran immediately (no delay) right after disconnect.
`ensure_connection()` did NOT check `_unpair_in_progress`, so the main update
loop also reconnected simultaneously, fighting the unpair task over `self.client`.
This caused the device to "change connection status" mid-unpair → error 22 (EINVAL).

**Fix 1:** Added `await asyncio.sleep(5.0)` at start of `_auto_unpair_on_auth_error`
to let BlueZ/ESP32 fully close the ACL connection before attempting unpair.

**Fix 2:** Added `if self._unpair_in_progress: return` at top of `ensure_connection()`
to prevent the main loop from reconnecting while unpair is in progress.

---

### Bug 5 — auto-unpair only cleared ONE proxy's bond

**Problem:**
`unpair_device()` called `client.unpair()` via a single proxy (whichever was
selected by `_select_best_proxy_device()`). When BOTH hci0 AND gl-s10 had stale
bonds, clearing only one left the other still corrupt.

**Fix:** Replaced single unpair call with new `_unpair_on_all_proxies()` method.
This iterates ALL visible proxies via `bluetooth.async_scanner_devices_by_address()`,
connects via each one independently, and calls `unpair()` on each. If any one
fails, it logs the error and continues to the next proxy.

Key log markers:
- `UNPAIR | MAC | Attempting via gl-s10-14a9f4` — starting per-proxy unpair
- `UNPAIR | MAC | Cleared bond on gl-s10-14a9f4` — success
- `UNPAIR | MAC | Failed via hci0: ...` — per-proxy failure (logged, continues)
- `UNPAIR | MAC | All-proxy unpair complete` — finished all proxies

---

## Key Technical Findings

### BLE Peripheral Stops Advertising When Connected

When a heater is persistently connected to hci0, it stops BLE advertising.
Other proxies (gl-s10, bedroom) cannot detect it during this time.
In `_select_best_proxy_device()` → "All options: [hci0:-127dBm]" only.

-127 dBm = BlueZ showing stale cached RSSI from before HA restart (pre-startup
artifact, not a real signal measurement). Actual connection is fine.

### How Bonds Eventually Self-Healed

After 82 disconnects on Kitchen, the overnight cycling eventually produced a
successful pair() call that created a fresh matching bond on both hci0 and the
heater. This is non-deterministic — depends on timing between hci0's bond state
and the heater's bond state converging during repeated connect/pair attempts.

The new multi-proxy unpair makes this deterministic: bond corruption is detected,
all proxies are explicitly cleared, next pair() is "Just Works" (no bond either side).

### gl-s10 Bond Risk (still present)

After self-healing via hci0, gl-s10 still has a stale bond for Kitchen/Living Room
from before the NVS wipe or from earlier pairing. When Kitchen eventually
connects via gl-s10 (force_reconnect or after hci0 disconnect), BOND_CORRUPT
will fire again. The new multi-proxy unpair code will handle this correctly.

---

## Files Modified This Session

- `custom_components/hass_ensto_ble/ensto_thermostat_manager.py`
  - `_auto_unpair_on_auth_error()`: Added 5-second delay + calls `_unpair_on_all_proxies()`
  - `_unpair_on_all_proxies()`: New method — iterates all visible proxies and unpairs each
  - `ensure_connection()`: Added `if self._unpair_in_progress: return` guard
  - `check_and_improve_connection()`: Added 3-second sleep after disconnect before reconnect
  - `connect()` force_reconnect path: Added 3-second sleep after disconnect
  - `connect()` pair() tracking: Added `_pair_fail_counts` per-proxy + proactive unpair at threshold=3
  - `connect()` **Bug 6**: Added EXCLUDED_PROXY_SKIP guard — if selected proxy matches
    `EXCLUDED_PROXY_PATTERNS` (hci0), immediately disconnect without calling `pair()`.
    This prevents hci0 from ever forming a BLE bond with heaters.
    Heater bond from hci0 would mismatch ESP32 proxy bonds → BOND_CORRUPT loop.
    Log marker: `EXCLUDED_PROXY_SKIP | MAC | Skipping pair/reads via excluded proxy hci0 - ...`
- `custom_components/hass_ensto_ble/__init__.py`
  - `force_reconnect` service: Added 3-second sleep after disconnect (both all and specific paths)
- `esphome/bluetooth-proxy.yaml`: Added "Erase BLE Bonds" lambda button (needs OTA flash)
- `esphome/gl-s10.yaml`: Added "Erase BLE Bonds" lambda button (needs OTA flash)

---

## Pending Items

- [ ] Monitor for BOND_CORRUPT when Kitchen migrates to gl-s10 — verify multi-proxy unpair works
- [ ] Press sync button for Kitchen/Living Room IF bond corruption loop restarts
  - After sync: multi-proxy unpair should handle both proxies automatically
- [ ] Bedroom proxy was offline/unreachable for a period — check stability
- [ ] gl-s10 NVS still likely has stale bonds for Kitchen and Living Room
  - Will be resolved automatically when next BOND_CORRUPT fires the new multi-proxy unpair
- [ ] OTA flash bedroom proxy to apply "Erase BLE Bonds" button (bluetooth-proxy.yaml updated)
- [ ] OTA flash gl-s10 to apply "Erase BLE Bonds" button (gl-s10.yaml updated)
- [ ] Push all changes to GitHub once heaters confirmed stable
- [ ] Update SUMMARY_ble_connectivity.md with final state
- [ ] Monitor EXCLUDED_PROXY_SKIP log entries — confirm hci0 no longer pairs with heaters

---

## Proxy Assignment Clarification

| Heater | Preferred Proxy | Status |
|--------|----------------|--------|
| Kitchen | gl-s10 (physical location: living room area) | Currently on hci0 |
| Living Room | gl-s10 | Likely on gl-s10 |
| Bedroom | bedroom proxy | Likely on bedroom proxy |

Migrate Kitchen to gl-s10: use `force_reconnect` service targeting Kitchen sensor.
Wait for gl-s10 to appear in "All options" first (Kitchen must stop advertising on hci0 first).
