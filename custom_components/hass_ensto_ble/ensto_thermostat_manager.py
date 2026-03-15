"""Support for Ensto BLE devices."""
import logging
import asyncio
import time
import os
from typing import Optional
from bleak import BleakClient
from bleak.exc import BleakError
from bleak_retry_connector import establish_connection, BleakClientWithServiceCache
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from .storage_manager import EnstoStorageManager
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
from homeassistant.util import dt as dt_util
from .data_coordinator import EnstoRealTimeCoordinator

# Grace period after startup where connection errors are logged as debug
STARTUP_GRACE_PERIOD_SECONDS = 120  # 2 minutes

# Minimum acceptable RSSI for stable BLE connection
# Below this threshold, connections will be unstable
MIN_RSSI_THRESHOLD = -80  # dBm

# Minimum RSSI improvement required to trigger reconnection to better proxy
# e.g., if current is -85 and best available is -70, difference is 15 dB > 10, so reconnect
MIN_RSSI_IMPROVEMENT_FOR_RECONNECT = 10  # dB

# Cooldown between reconnection attempts to prevent loops
RECONNECT_COOLDOWN_SECONDS = 300  # 5 minutes

# Circuit breaker: stop bond-corrupt loops that would otherwise run forever and slow HA
BOND_CORRUPT_MAX_CYCLES = 3       # Stop after this many consecutive unpair cycles
BOND_CORRUPT_BACKOFF_MINUTES = 30  # Auto-retry after this many minutes

# Proxy sources to exclude from selection (e.g., internal Bluetooth adapters)
# These will only be used as last resort if no other proxies are available
# Use source name patterns (case-insensitive partial match)
EXCLUDED_PROXY_PATTERNS = ["hci0", "hci1", "hci2"]  # Exclude internal BT adapters

# Set to True to NEVER use excluded proxies (not even as fallback)
# This prevents BLE bonding conflicts - all connections go through ESP32 proxies only
# Enable this after running unpair_device service to ensure clean re-pairing via ESP32
# NOTE: Set to False while bedroom proxy is unstable - need hci0 as emergency fallback
BLOCK_EXCLUDED_PROXIES_COMPLETELY = False

# ESP32 proxy NVS bond erase buttons — pressed when a proxy has a stale NVS bond
# Maps source name pattern (case-insensitive partial match) → HA button entity ID
# Check HA Developer Tools → States for exact entity IDs if these change
PROXY_NVS_ERASE_BUTTONS: dict[str, str] = {
    "gl-s10": "button.bluetooth_glinet_gl_s10_erase_ble_bonds",
    "bedroom": "button.esp_ensto_bedroom_erase_ble_bonds",
}

# ESP32 proxy restart buttons — pressed during auto-recovery to fully reset BLE stack
# After restart the proxy comes back with clean state, improving fresh-pair success rate
PROXY_RESTART_BUTTONS: dict[str, str] = {
    "gl-s10": "button.bluetooth_glinet_gl_s10_restart",
    "bedroom": "button.esp_ensto_bedroom_restart",
}

# Seconds to wait after restarting a proxy before attempting fresh connection
PROXY_RESTART_WAIT_SECONDS = 90

# AUTH_FAILED cooldown to use during startup grace period (much shorter than runtime cooldown)
# At startup, bond mismatches are expected and self-heal quickly; 600s would cause a 10-min dead zone
STARTUP_AUTH_FAILED_COOLDOWN = 30

# BLE diagnostic log file
BLE_DIAG_LOG_PATH = "/config/logs/ensto_ble_diagnostics.log"

# Set to True to redirect all BLE errors to diagnostic log instead of HA log
REDIRECT_ERRORS_TO_DIAG_LOG = True


def _write_ble_diag_log_sync(message: str, level: str = "INFO") -> None:
    """Synchronous file write - run in executor to avoid blocking."""
    os.makedirs(os.path.dirname(BLE_DIAG_LOG_PATH), exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(BLE_DIAG_LOG_PATH, "a") as f:
        f.write(f"[{timestamp}] [{level}] {message}\n")


def _write_ble_diag_log(message: str, level: str = "INFO") -> None:
    """Write to dedicated BLE diagnostic log file (non-blocking when in async context).

    Args:
        message: The log message
        level: Log level (DEBUG, INFO, WARNING, ERROR)
    """
    try:
        # Check if we're running inside an async event loop
        try:
            loop = asyncio.get_running_loop()
            # We're in an async context - schedule the write in an executor
            loop.run_in_executor(None, _write_ble_diag_log_sync, message, level)
        except RuntimeError:
            # No running loop - we can do sync I/O safely
            _write_ble_diag_log_sync(message, level)
    except Exception:
        pass  # Don't fail if logging fails


class _BLEDiagLogger:
    """Logger that redirects BLE errors/warnings to diagnostic file instead of HA log.

    This keeps the HA core log clean while capturing all BLE diagnostics.
    - DEBUG and INFO go to HA log as normal
    - WARNING and ERROR go to /config/logs/ensto_ble_diagnostics.log
    """

    def __init__(self, name: str):
        self._ha_logger = logging.getLogger(name)

    def debug(self, msg, *args, **kwargs):
        """Debug messages go to HA log as normal."""
        self._ha_logger.debug(msg, *args, **kwargs)

    def info(self, msg, *args, **kwargs):
        """Info messages go to HA log as normal."""
        self._ha_logger.info(msg, *args, **kwargs)

    def warning(self, msg, *args, **kwargs):
        """Warnings go to diagnostic file if redirect enabled."""
        try:
            formatted = msg % args if args else str(msg)
        except (TypeError, ValueError):
            formatted = str(msg)
        if REDIRECT_ERRORS_TO_DIAG_LOG:
            _write_ble_diag_log(formatted, "WARNING")
        else:
            self._ha_logger.warning(msg, *args, **kwargs)

    def error(self, msg, *args, **kwargs):
        """Errors go to diagnostic file if redirect enabled."""
        try:
            formatted = msg % args if args else str(msg)
        except (TypeError, ValueError):
            formatted = str(msg)
        if REDIRECT_ERRORS_TO_DIAG_LOG:
            _write_ble_diag_log(formatted, "ERROR")
        else:
            self._ha_logger.error(msg, *args, **kwargs)


from .const import (
    MANUFACTURER_ID,
    ERROR_CODES_BYTE0,
    ERROR_CODES_BYTE1,
    ACTIVE_MODES,
    EXTERNAL_CONTROL_MODES,
    MODE_MAP,
    CURRENCY_MAP,
    CURRENCY_SYMBOLS,
    DEVICE_NAME_UUID,
    MODEL_NUMBER_UUID,
    SOFTWARE_REVISION_UUID,
    HARDWARE_REVISION_UUID,
    DATE_AND_TIME_UUID,
    DAYLIGHT_SAVING_UUID,
    HEATING_MODE_UUID,
    BOOST_UUID,
    FLOOR_LIMITS_UUID,
    ADAPTIVE_TEMPERATURE_CONTROL_UUID,
    HEATING_POWER_UUID,
    FLOOR_AREA_UUID,
    CALIBRATION_VALUE_FOR_ROOM_TEMPERATURE_UUID,
    ENERGY_UNIT_UUID,
    CALENDAR_CONTROL_UUID,
    CALENDAR_DAY_UUID,
    VACATION_TIME_UUID,
    CALENDAR_MODE_UUID,
    FACTORY_RESET_ID_UUID,
    MONITORING_DATA_UUID,
    REAL_TIME_INDICATION_POWER_CONSUMPTION_UUID,
    FORCE_CONTROL_UUID,
)

# Use custom logger that redirects errors/warnings to diagnostic file
_LOGGER = _BLEDiagLogger(__name__)

class EnstoThermostatManager:
    """Manager for Ensto BLE thermostats."""

    def __init__(self, hass: HomeAssistant, mac_address: str, config_entry_id: Optional[str] = None) -> None:
        """Initialize the manager."""
        self.hass = hass
        self.mac_address = mac_address
        self.config_entry_id = config_entry_id
        self.client: Optional[BleakClient] = None
        self._connect_lock = asyncio.Lock()
        self.scanner = None
        self.storage_manager = EnstoStorageManager(hass)
        self.model_number = None
        self.device_name = None
        self.real_time_coordinator = None
        self._startup_time = time.monotonic()
        # Connection state tracking
        self._was_connected = False
        self._last_connected_time: Optional[datetime] = None
        self._last_disconnect_time: Optional[datetime] = None
        self._disconnect_count = 0  # Actual connection drops (state changes)
        self._disconnect_events: list[dict] = []  # Detailed history (last 20 events)
        self._current_disconnect_start: Optional[datetime] = None
        self._last_rssi: Optional[int] = None
        self._last_proxy: Optional[str] = None
        self._actual_connection_proxy: Optional[str] = None  # Proxy used for actual BLE connection (not advertisement source)
        self._actual_connection_rssi: Optional[int] = None   # RSSI at connection time from proxy selection
        self._available_proxies: list[dict] = []  # Proxies seen at last connection attempt
        self._last_reconnect_attempt: Optional[datetime] = None  # Cooldown tracking
        self._forced_reconnect_count = 0  # Track how many times we forced reconnect
        self._auth_failed_adapters: dict[str, datetime] = {}  # Adapters that failed with AuthenticationFailed
        self._auth_failed_cooldown = 600  # 10 minutes cooldown for failed adapters
        self._pair_fail_counts: dict[str, int] = {}  # Consecutive pair() failures per proxy source
        self._pair_fail_threshold = 3  # Trigger proactive multi-proxy unpair after this many failures
        self._current_connection_source: Optional[str] = None  # Track source during connection attempt
        self._vacation_supported: Optional[bool] = None  # Track if device supports vacation characteristic
        self._unpair_in_progress: bool = False  # Guard against concurrent unpair tasks (double-trigger bug)
        self._bond_corrupt_cycle_count: int = 0  # Consecutive bond-corrupt → unpair cycles
        self._bond_corrupt_stopped: bool = False  # Circuit breaker: too many cycles
        self._bond_corrupt_stopped_at: Optional[datetime] = None
        self._auto_recovery_attempts: int = 0  # How many proxy-restart recoveries have been tried

    def _is_in_startup_grace_period(self) -> bool:
        """Check if we're still in the startup grace period."""
        return (time.monotonic() - self._startup_time) < STARTUP_GRACE_PERIOD_SECONDS

    def _get_device_identifier(self) -> str:
        """Get a human-readable device identifier for logging."""
        if self.device_name:
            return f"{self.device_name} ({self.mac_address})"
        return self.mac_address

    def _track_disconnection(self, error_msg: str = "", operation: str = "") -> None:
        """Track actual disconnection event (connection state change)."""
        # Only count if we were previously connected (actual state change)
        if not self._was_connected:
            return  # Already disconnected, don't double-count

        now = datetime.now()
        self._was_connected = False
        self._disconnect_count += 1
        self._last_disconnect_time = now
        self._current_disconnect_start = now

        # Capture signal info at time of disconnect
        signal_info = self.get_ble_signal_info()
        rssi_at_disconnect = signal_info.get('rssi') if signal_info else self._last_rssi
        proxy_at_disconnect = signal_info.get('source_name') if signal_info else self._last_proxy

        # Store context for this disconnect
        self._last_disconnect_error = error_msg[:200] if error_msg else "unknown"
        self._last_disconnect_operation = operation or "unknown"

        _LOGGER.warning(
            "[%s] Connection lost #%d during '%s' (RSSI: %s, Proxy: %s, Error: %s)",
            self._get_device_identifier(),
            self._disconnect_count,
            operation or "unknown",
            rssi_at_disconnect,
            proxy_at_disconnect,
            error_msg[:100] if error_msg else "unknown"
        )

        # Write to diagnostic log
        _write_ble_diag_log(
            f"DISCONNECT | {self._get_device_identifier()} | "
            f"Count: {self._disconnect_count} | Op: {operation or 'unknown'} | "
            f"RSSI: {rssi_at_disconnect} | Proxy: {proxy_at_disconnect} | "
            f"Error: {error_msg[:150] if error_msg else 'unknown'}"
        )

    def _track_reconnection(self) -> None:
        """Track successful reconnection after a disconnect."""
        now = datetime.now()
        downtime_seconds = None

        if self._current_disconnect_start:
            downtime_seconds = (now - self._current_disconnect_start).total_seconds()

        # Record the disconnect event with full details
        if self._last_disconnect_time and not self._was_connected:
            event = {
                'disconnect_time': self._last_disconnect_time.isoformat(),
                'reconnect_time': now.isoformat(),
                'downtime_seconds': round(downtime_seconds, 1) if downtime_seconds else None,
                'rssi': self._last_rssi,
                'proxy': self._last_proxy,
                'operation': getattr(self, '_last_disconnect_operation', 'unknown'),
                'error': getattr(self, '_last_disconnect_error', 'unknown'),
            }
            self._disconnect_events.append(event)
            # Keep only last 20 events
            self._disconnect_events = self._disconnect_events[-20:]

            _LOGGER.info(
                "[%s] Reconnected after %.1f seconds downtime",
                self._get_device_identifier(),
                downtime_seconds or 0
            )

            # Write to diagnostic log
            _write_ble_diag_log(
                f"RECONNECT | {self._get_device_identifier()} | "
                f"Downtime: {(downtime_seconds or 0):.1f}s | "
                f"Prev RSSI: {self._last_rssi} | Prev Proxy: {self._last_proxy}"
            )

        self._was_connected = True
        self._last_connected_time = now
        self._current_disconnect_start = None

        # Update signal info on successful connection
        signal_info = self.get_ble_signal_info()
        if signal_info:
            self._last_rssi = signal_info.get('rssi')
            self._last_proxy = signal_info.get('source_name')

    async def check_and_improve_connection(self) -> bool:
        """Check if current connection has poor signal and better proxy available.

        If current RSSI is below threshold AND a significantly better proxy exists,
        force disconnect and reconnect through the better proxy.

        Returns:
            True if reconnection was triggered, False otherwise
        """
        # Check cooldown - don't reconnect too frequently
        now = datetime.now()
        if self._last_reconnect_attempt:
            seconds_since_last = (now - self._last_reconnect_attempt).total_seconds()
            if seconds_since_last < RECONNECT_COOLDOWN_SECONDS:
                _LOGGER.debug(
                    "[%s] Skipping connection quality check - cooldown active (%ds remaining)",
                    self._get_device_identifier(),
                    int(RECONNECT_COOLDOWN_SECONDS - seconds_since_last)
                )
                return False

        # Use actual connection proxy/RSSI, not advertisement source.
        # _last_proxy/_last_rssi come from async_last_service_info() (advertisement source),
        # which may differ from the actual connection proxy. For example, bedroom heater may
        # be connected via bedroom proxy at -50 dBm, but _last_proxy shows gl-s10 at -86 dBm
        # because gl-s10 was the last scanner to see the advertisement before connection.
        # _actual_connection_proxy/_actual_connection_rssi are set from _current_connection_source
        # at the moment connect() succeeds, giving the true connection path.
        current_proxy = self._actual_connection_proxy or self._last_proxy
        current_rssi = self._actual_connection_rssi if self._actual_connection_proxy else self._last_rssi

        if current_rssi is None or current_proxy is None:
            return False

        # Check if current proxy is an excluded one (like hci0)
        current_is_excluded = any(
            pattern.lower() in (current_proxy or "").lower()
            for pattern in EXCLUDED_PROXY_PATTERNS
        )

        # Only consider reconnecting if current signal is below threshold OR on excluded proxy
        if current_rssi >= MIN_RSSI_THRESHOLD and not current_is_excluded:
            _LOGGER.debug(
                "[%s] Connection quality OK (RSSI: %d dBm via %s)",
                self._get_device_identifier(), current_rssi, current_proxy
            )
            return False

        # Check what alternatives are available
        device, best_rssi, best_proxy = self._select_best_proxy_device()

        if not device or best_rssi is None:
            return False

        # Calculate improvement
        improvement = best_rssi - current_rssi

        _LOGGER.debug(
            "[%s] Connection quality check: current %d dBm via %s%s, best available %d dBm via %s (improvement: %d dB)",
            self._get_device_identifier(), current_rssi, current_proxy,
            " [EXCLUDED]" if current_is_excluded else "",
            best_rssi, best_proxy, improvement
        )

        # Decide whether to reconnect:
        # - If on excluded proxy (hci0), reconnect only if non-excluded proxy has BETTER signal
        # - Otherwise, require significant improvement
        should_reconnect = False
        reason = ""

        # Check if best proxy is also excluded
        best_is_excluded = any(
            pattern.lower() in (best_proxy or "").lower()
            for pattern in EXCLUDED_PROXY_PATTERNS
        )

        if current_is_excluded and not best_is_excluded and improvement >= 0:
            # On excluded proxy - switch to preferred proxy only if signal is equal or better
            # This prevents switching to worse signal and causing AuthenticationFailed loops
            should_reconnect = True
            reason = f"escaping excluded proxy {current_proxy} (improvement: {improvement} dB)"
        # NOTE: Inter-ESP32 proxy roaming (non-excluded → non-excluded) is intentionally
        # disabled here. Roaming between ESP32 proxies risks BLE bond corruption if the
        # target proxy has a stale bond from a previous session, causing a bond-corrupt
        # loop that requires the physical sync button to resolve.
        # We only roam to escape hci0 (excluded proxy). Stay on any non-excluded proxy
        # regardless of signal quality — a weak but stable connection beats a roam that
        # could cause a multi-hour bond-corrupt outage.
        else:
            _LOGGER.debug(
                "[%s] On non-excluded proxy %s (%d dBm) - not roaming to %s (%d dBm, +%d dB) "
                "to avoid bond corruption risk",
                self._get_device_identifier(), current_proxy, current_rssi,
                best_proxy, best_rssi, improvement
            )
            return False

        if not should_reconnect:
            return False

        # We have a reason to reconnect - do it
        _LOGGER.warning(
            "[%s] Forcing reconnect (%s): %s (%d dBm) -> %s (%d dBm)",
            self._get_device_identifier(), reason, current_proxy, current_rssi, best_proxy, best_rssi
        )

        _write_ble_diag_log(
            f"FORCE_RECONNECT | {self._get_device_identifier()} | "
            f"Reason: {reason} | "
            f"From: {current_proxy} ({current_rssi} dBm) | "
            f"To: {best_proxy} ({best_rssi} dBm)"
        )

        # Track this attempt
        self._last_reconnect_attempt = now
        self._forced_reconnect_count += 1

        # Disconnect current connection
        try:
            if self.client and self.client.is_connected:
                await self.client.disconnect()
            self.client = None
            self._was_connected = False

            # Wait for the heater to start advertising after disconnect, and for
            # ESP32 proxies to scan and relay the advertisement to HA.
            # Without this delay, _select_best_proxy_device() only sees the local hci0
            # adapter (which reconnects instantly), and the proxy migration never happens.
            # Scan interval is 320ms; allow 3s for at least one scan + ESPHome relay.
            await asyncio.sleep(3.0)

            # Reconnect (will use smart proxy selection)
            await self.connect()

            _LOGGER.info(
                "[%s] Forced reconnect successful - now connected via %s",
                self._get_device_identifier(), self._last_proxy
            )
            return True

        except Exception as e:
            _LOGGER.error(
                "[%s] Forced reconnect failed: %s",
                self._get_device_identifier(), e
            )
            _write_ble_diag_log(
                f"FORCE_RECONNECT_FAILED | {self._get_device_identifier()} | Error: {str(e)[:100]}"
            )
            return False

    def get_disconnect_stats(self) -> dict:
        """Get connection statistics for this device."""
        now = datetime.now()

        # Calculate current downtime if disconnected
        current_downtime = None
        if self._current_disconnect_start and not self._was_connected:
            current_downtime = round((now - self._current_disconnect_start).total_seconds(), 1)

        # Calculate average downtime from recent events
        downtimes = [e['downtime_seconds'] for e in self._disconnect_events if e.get('downtime_seconds')]
        avg_downtime = round(sum(downtimes) / len(downtimes), 1) if downtimes else None

        # Count disconnects in last hour/24h
        cutoff_1h = now - timedelta(hours=1)
        cutoff_24h = now - timedelta(hours=24)
        disconnects_1h = sum(1 for e in self._disconnect_events
                           if datetime.fromisoformat(e['disconnect_time']) > cutoff_1h)
        disconnects_24h = sum(1 for e in self._disconnect_events
                            if datetime.fromisoformat(e['disconnect_time']) > cutoff_24h)

        # Count which operations caused most disconnects (for diagnosis)
        operation_counts = {}
        for e in self._disconnect_events:
            op = e.get('operation', 'unknown')
            operation_counts[op] = operation_counts.get(op, 0) + 1

        # Get last error details
        last_error = getattr(self, '_last_disconnect_error', None)
        last_operation = getattr(self, '_last_disconnect_operation', None)

        return {
            'connected': self._was_connected,
            'total_disconnects': self._disconnect_count,
            'disconnects_last_hour': disconnects_1h,
            'disconnects_last_24h': disconnects_24h,
            'last_disconnect': self._last_disconnect_time.isoformat() if self._last_disconnect_time else None,
            'last_connected': self._last_connected_time.isoformat() if self._last_connected_time else None,
            'current_downtime_seconds': current_downtime,
            'avg_downtime_seconds': avg_downtime,
            'last_rssi': self._actual_connection_rssi if self._actual_connection_proxy else self._last_rssi,
            'last_proxy': self._actual_connection_proxy or self._last_proxy,
            'last_error': last_error,
            'last_operation': last_operation,
            'operations_causing_disconnects': operation_counts,
            'recent_events': self._disconnect_events[-5:],  # Last 5 events for attributes
            'available_proxies': self._available_proxies,  # All proxies seen at last connection
        }

    def get_ble_signal_info(self) -> dict | None:
        """Get BLE signal strength and proxy source information."""
        try:
            service_info = bluetooth.async_last_service_info(self.hass, self.mac_address)
            if service_info:
                # Check if TX power is advertised (helps diagnose weak signal)
                tx_power = None
                if service_info.advertisement and service_info.advertisement.tx_power is not None:
                    tx_power = service_info.advertisement.tx_power

                return {
                    'rssi': service_info.rssi,
                    'source_mac': service_info.source,
                    'source_name': self._resolve_proxy_name(service_info.source),
                    'tx_power': tx_power,  # Will be None if not advertised
                }
            return None
        except Exception as e:
            _LOGGER.debug("Error getting BLE signal info for [%s]: %s", self.mac_address, e)
            return None

    def diagnose_ble_environment(self) -> dict:
        """Diagnose BLE environment by comparing RSSI of all visible devices.

        Returns dict with:
        - ensto_devices: RSSI of Ensto thermostats per proxy
        - other_devices: Sample of other BLE devices with RSSI for comparison
        - proxies: List of active BLE proxies/scanners
        """
        try:
            result = {
                'ensto_devices': [],
                'other_devices': [],
                'proxies': [],
                'diagnosis': []
            }

            # Get all discovered BLE devices
            all_service_info = bluetooth.async_discovered_service_info(self.hass)

            proxy_devices = {}  # Track devices per proxy

            for info in all_service_info:
                source_name = self._resolve_proxy_name(info.source)
                rssi = info.rssi
                address = info.address
                name = info.name or "Unknown"

                # Track proxy
                if source_name not in proxy_devices:
                    proxy_devices[source_name] = {'ensto': [], 'other': []}
                    result['proxies'].append(source_name)

                # Check if this is an Ensto device (manufacturer ID 0x2806)
                is_ensto = False
                if info.advertisement and info.advertisement.manufacturer_data:
                    if MANUFACTURER_ID in info.advertisement.manufacturer_data:
                        is_ensto = True

                device_info = {
                    'address': address,
                    'name': name,
                    'rssi': rssi,
                    'proxy': source_name,
                }

                if is_ensto:
                    proxy_devices[source_name]['ensto'].append(device_info)
                    result['ensto_devices'].append(device_info)
                else:
                    proxy_devices[source_name]['other'].append(device_info)

            # Get top 5 strongest non-Ensto devices for comparison
            all_other = []
            for proxy_data in proxy_devices.values():
                all_other.extend(proxy_data['other'])

            # Sort by RSSI (strongest first) and take top 10
            all_other.sort(key=lambda x: x['rssi'], reverse=True)
            result['other_devices'] = all_other[:10]

            # Generate diagnosis
            if result['ensto_devices'] and result['other_devices']:
                avg_ensto_rssi = sum(d['rssi'] for d in result['ensto_devices']) / len(result['ensto_devices'])
                avg_other_rssi = sum(d['rssi'] for d in result['other_devices']) / len(result['other_devices'])

                result['avg_ensto_rssi'] = round(avg_ensto_rssi, 1)
                result['avg_other_rssi'] = round(avg_other_rssi, 1)
                rssi_diff = avg_other_rssi - avg_ensto_rssi

                if rssi_diff > 15:
                    result['diagnosis'].append(
                        f"Ensto devices are {rssi_diff:.0f} dB weaker than other BLE devices. "
                        "This suggests Ensto thermostats have low TX power or poor antennas."
                    )
                elif rssi_diff > 5:
                    result['diagnosis'].append(
                        f"Ensto devices are {rssi_diff:.0f} dB weaker than average. "
                        "Slightly lower than typical BLE devices."
                    )
                else:
                    result['diagnosis'].append(
                        "Ensto RSSI is comparable to other BLE devices. "
                        "Issue may be environmental (interference, obstacles)."
                    )

                # Check if any Ensto device has very weak signal
                weak_ensto = [d for d in result['ensto_devices'] if d['rssi'] < -80]
                if weak_ensto:
                    result['diagnosis'].append(
                        f"{len(weak_ensto)} Ensto device(s) have critically weak signal (<-80 dBm). "
                        "Consider moving proxy closer or checking for interference."
                    )

            return result

        except Exception as e:
            _LOGGER.error("Error diagnosing BLE environment: %s", e)
            return {'error': str(e)}

    def _resolve_proxy_name(self, proxy_mac: str) -> str:
        """Resolve proxy MAC to friendly name from device registry."""
        if not proxy_mac:
            return "Unknown"
        try:
            device_registry = dr.async_get(self.hass)
            for device in device_registry.devices.values():
                for conn_type, conn_id in device.connections:
                    if conn_type == 'bluetooth' and conn_id.upper() == proxy_mac.upper():
                        return device.name or proxy_mac
            return proxy_mac  # Fallback to MAC if no name found
        except Exception:
            return proxy_mac

    def _log_connection_error(self, message: str, *args) -> None:
        """Log connection error with device identification."""
        device_id = self._get_device_identifier()
        prefixed_message = f"[{device_id}] {message}"
        if self._is_in_startup_grace_period():
            _LOGGER.debug(f"[Startup] {prefixed_message}", *args)
        else:
            _LOGGER.debug(prefixed_message, *args)  # Reduced to debug - tracking handles logging

    def _log_ble_error(self, operation: str, error: Exception) -> None:
        """Log BLE error with device identification."""
        device_id = self._get_device_identifier()
        if self._is_in_startup_grace_period():
            _LOGGER.debug("[Startup] [%s] BLE error %s: %s", device_id, operation, error)
        else:
            _LOGGER.debug("[%s] BLE error %s: %s", device_id, operation, error)  # Reduced to debug

    def _handle_connection_lost(self, error_msg: str = "", operation: str = "") -> None:
        """Handle connection loss - track and clear client."""
        if self._was_connected:
            self._track_disconnection(error_msg, operation)
        # Auto-unpair on bond corruption to force fresh re-pairing on next connect
        error_lower = error_msg.lower()
        if "insufficient authorization" in error_lower or "insufficient authentication" in error_lower:
            _write_ble_diag_log(
                f"BOND_CORRUPT | {self.mac_address} | Insufficient authorization detected - scheduling auto-unpair"
            )
            # Guard against duplicate tasks: set flag SYNCHRONOUSLY here (before any task runs)
            # so that multiple rapid calls to _handle_connection_lost (one per pending BLE op)
            # only create a single unpair task.
            if not self._unpair_in_progress:
                self._unpair_in_progress = True
                self.hass.async_create_task(self._auto_unpair_on_auth_error())
            else:
                _write_ble_diag_log(
                    f"BOND_CORRUPT | {self.mac_address} | Auto-unpair already in progress, skipping duplicate"
                )
        self.client = None

    async def _auto_unpair_on_auth_error(self) -> None:
        """Auto-unpair device when bond corruption is detected.

        Called as an asyncio task scheduled by _handle_connection_lost.
        The _unpair_in_progress flag is already set by the caller synchronously
        to prevent duplicate tasks from being created.
        """
        device_id = self._get_device_identifier()
        try:
            # Wait for BlueZ/ESP32 to fully close the ACL connection before attempting
            # unpair. Without this delay, RemoveDevice fails with error 22 (EINVAL)
            # because the connection teardown hasn't completed yet.
            await asyncio.sleep(5.0)
            _LOGGER.warning("[%s] Bond corruption detected - auto-unpairing on all proxies", device_id)
            await self._unpair_on_all_proxies()

            # Increment cycle counter and trip circuit breaker if too many loops
            self._bond_corrupt_cycle_count += 1
            _write_ble_diag_log(
                f"BOND_CORRUPT | {device_id} | "
                f"Unpair cycle {self._bond_corrupt_cycle_count}/{BOND_CORRUPT_MAX_CYCLES}"
            )
            if self._bond_corrupt_cycle_count >= BOND_CORRUPT_MAX_CYCLES:
                self._bond_corrupt_stopped = True
                self._bond_corrupt_stopped_at = datetime.now()
                _write_ble_diag_log(
                    f"BOND_CORRUPT | {device_id} | "
                    f"CIRCUIT BREAKER: pausing after {self._bond_corrupt_cycle_count} cycles. "
                    f"Triggering auto-recovery (proxy restart + config reload). "
                    f"Auto-retry in {BOND_CORRUPT_BACKOFF_MINUTES} min if recovery fails.",
                    level="ERROR"
                )
                _LOGGER.error(
                    "[%s] Bond corruption loop stopped after %d cycles. "
                    "Triggering automatic recovery (proxy restart + integration reload).",
                    device_id, self._bond_corrupt_cycle_count
                )
                if self._auto_recovery_attempts == 0 and self.config_entry_id:
                    # First failure: attempt automatic recovery before bothering the user
                    self._auto_recovery_attempts += 1
                    self.hass.async_create_task(
                        self._do_auto_recovery(),
                        name=f"ensto_auto_recovery_{self.mac_address}"
                    )
                else:
                    # Recovery already attempted (or no entry ID to reload) — notify user
                    heater_name = self.device_name or self.mac_address
                    try:
                        await self.hass.services.async_call(
                            "persistent_notification",
                            "create",
                            {
                                "message": (
                                    f"**{heater_name}** is stuck in a BLE bond corruption loop.\n\n"
                                    f"Automatic recovery was attempted but did not resolve the issue.\n\n"
                                    f"**Try:** Reload the Ensto integration, or restart Home Assistant."
                                ),
                                "title": f"Ensto heater needs attention: {heater_name}",
                                "notification_id": f"ensto_bond_{self.mac_address.replace(':', '_')}",
                            }
                        )
                    except Exception:
                        pass

        except Exception as e:
            _LOGGER.debug("[%s] Auto-unpair failed (will retry on next auth error): %s", device_id, e)
        finally:
            self._unpair_in_progress = False

    async def _do_auto_recovery(self) -> None:
        """Restart relevant ESP32 proxies then reload this config entry.

        Called when the bond-corrupt circuit breaker trips.  The sequence:
        1. Erase NVS bonds on every proxy this heater has recently seen.
        2. Restart those proxies so their BLE stacks come up completely fresh.
        3. Wait for the proxy to re-initialize (PROXY_RESTART_WAIT_SECONDS).
        4. Reload our own config entry — creates a fresh EnstoThermostatManager
           with empty _auth_failed_adapters and _bond_corrupt state, so the
           next setup attempt starts from a clean slate.
        """
        device_id = self._get_device_identifier()
        entry_id = self.config_entry_id
        _write_ble_diag_log(
            f"AUTO_RECOVERY | {self.mac_address} | "
            f"Starting: erase NVS bonds → restart proxies → reload config entry"
        )

        # Collect the non-excluded proxies this heater has recently seen
        relevant_proxies = [
            p["proxy"] for p in self._available_proxies
            if not any(ex.lower() in p["proxy"].lower() for ex in EXCLUDED_PROXY_PATTERNS)
        ]

        # Step 1: Erase NVS bonds on relevant proxies
        for pattern, entity_id in PROXY_NVS_ERASE_BUTTONS.items():
            for proxy_name in relevant_proxies:
                if pattern.lower() in proxy_name.lower():
                    _write_ble_diag_log(
                        f"AUTO_RECOVERY | {self.mac_address} | "
                        f"Erasing NVS bonds on {proxy_name} via {entity_id}"
                    )
                    try:
                        await self.hass.services.async_call(
                            "button", "press", {"entity_id": entity_id}
                        )
                    except Exception as e:
                        _LOGGER.debug("[%s] AUTO_RECOVERY: NVS erase failed for %s: %s", device_id, entity_id, e)
                    break

        await asyncio.sleep(2)  # Brief pause between erase and restart

        # Step 2: Restart relevant proxies
        restarted = set()
        for pattern, entity_id in PROXY_RESTART_BUTTONS.items():
            for proxy_name in relevant_proxies:
                if pattern.lower() in proxy_name.lower() and pattern not in restarted:
                    _write_ble_diag_log(
                        f"AUTO_RECOVERY | {self.mac_address} | "
                        f"Restarting proxy {proxy_name} via {entity_id}"
                    )
                    try:
                        await self.hass.services.async_call(
                            "button", "press", {"entity_id": entity_id}
                        )
                        restarted.add(pattern)
                    except Exception as e:
                        _LOGGER.debug("[%s] AUTO_RECOVERY: proxy restart failed for %s: %s", device_id, entity_id, e)
                    break

        if not restarted:
            _write_ble_diag_log(
                f"AUTO_RECOVERY | {self.mac_address} | "
                f"No restartable proxy found in {relevant_proxies} — skipping restart wait"
            )
        else:
            # Step 3: Wait for proxies to restart and re-initialize BLE stack
            _write_ble_diag_log(
                f"AUTO_RECOVERY | {self.mac_address} | "
                f"Waiting {PROXY_RESTART_WAIT_SECONDS}s for proxy to restart..."
            )
            await asyncio.sleep(PROXY_RESTART_WAIT_SECONDS)

        # Step 4: Reload config entry — creates fresh manager, resets all bond state
        if entry_id:
            _write_ble_diag_log(
                f"AUTO_RECOVERY | {self.mac_address} | "
                f"Reloading config entry {entry_id}"
            )
            try:
                await self.hass.config_entries.async_reload(entry_id)
            except Exception as e:
                _LOGGER.debug("[%s] AUTO_RECOVERY: config entry reload failed: %s", device_id, e)

    async def _unpair_on_all_proxies(self) -> None:
        """Unpair device via every visible proxy to clear stale bonds on all adapters.

        Bond corruption happens when one side has a bond and the other doesn't.
        After a sync-button press the heater clears its bond, but hci0 and each
        ESP32 proxy still store the old bond independently.  We must unpair via
        each proxy separately to clear all of them.
        """
        device_id = self._get_device_identifier()

        if not hasattr(bluetooth, 'async_scanner_devices_by_address'):
            await self.unpair_device()
            return

        scanner_devices = bluetooth.async_scanner_devices_by_address(
            self.hass, self.mac_address, connectable=True
        )
        if not scanner_devices:
            _write_ble_diag_log(f"UNPAIR | {device_id} | No proxies visible, skipping all-proxy unpair")
            return

        unpaired_any = False
        for scanner_device in scanner_devices:
            ble_device = scanner_device.ble_device
            scanner = scanner_device.scanner
            source_name = scanner.name if scanner.name else scanner.source
            source = scanner.source

            # Skip excluded proxies (hci0 etc.) — EXCLUDED_PROXY_SKIP already prevents
            # them from forming bonds, so there is nothing to clear on their side.
            is_excluded = any(
                p.lower() in source.lower() or p.lower() in source_name.lower()
                for p in EXCLUDED_PROXY_PATTERNS
            )
            if is_excluded:
                _write_ble_diag_log(
                    f"UNPAIR | {device_id} | Skipping excluded proxy {source_name} "
                    f"(EXCLUDED_PROXY_SKIP prevents bond formation)"
                )
                continue

            client = None
            try:
                _write_ble_diag_log(f"UNPAIR | {device_id} | Attempting via {source_name}")
                client = await establish_connection(
                    BleakClientWithServiceCache, ble_device, self.mac_address
                )
                await client.unpair()
                _write_ble_diag_log(f"UNPAIR | {device_id} | Cleared bond on {source_name}")
                unpaired_any = True
            except Exception as e:
                err_str = str(e)
                # ESPHome proxy unpair race: the proxy calls esp_ble_remove_bond_device()
                # and then disconnects. The disconnect notification arrives at bleak-esphome
                # BEFORE the unpair response, causing this specific error. The bond WAS
                # cleared — treat it as success.
                if "BluetoothDeviceUnpairingRes" in err_str or (
                    "changed connection status" in err_str and "Unpairing" in err_str
                ):
                    _write_ble_diag_log(
                        f"UNPAIR | {device_id} | Cleared bond on {source_name} "
                        f"(disconnect raced unpair response — bond erased)"
                    )
                    unpaired_any = True
                else:
                    _write_ble_diag_log(
                        f"UNPAIR | {device_id} | Failed via {source_name}: {err_str[:100]}"
                    )
            finally:
                if client is not None:
                    try:
                        await client.disconnect()
                    except Exception:
                        pass

            # Brief pause between proxy unpairs to let adapters settle
            await asyncio.sleep(2.0)

        if unpaired_any:
            self.client = None
            self._was_connected = False
            self._auth_failed_adapters.clear()
            _write_ble_diag_log(f"UNPAIR | {device_id} | All-proxy unpair complete")

    def get_real_time_coordinator(self):
        if not self.real_time_coordinator:
            self.real_time_coordinator = EnstoRealTimeCoordinator(self)
        return self.real_time_coordinator

    def supports_external_control(self) -> bool:
        """Check if firmware supports external control (1.14+)."""
        if not hasattr(self, 'sw_version') or not self.sw_version:
            return False
        try:
            # Parse version like "1.14.0;..." -> 1.14
            version_str = self.sw_version.split(';')[0]
            parts = version_str.split('.')
            major = int(parts[0])
            minor = int(parts[1]) if len(parts) > 1 else 0
            return (major, minor) >= (1, 14)
        except (ValueError, IndexError):
            _LOGGER.debug("Could not parse firmware version: %s", self.sw_version)
            return False

    def setup(self) -> None:
        """Set up the scanner when needed."""
        self.scanner = bluetooth.async_get_scanner(self.hass)

    async def initialize(self) -> None:
        """Initialize the connection."""
        await self.connect()

    async def cleanup(self) -> None:
        """Clean up the connection."""
        try:
            if self.client and self.client.is_connected:
                await self.client.disconnect()
        except Exception as e:
            _LOGGER.debug("Error during cleanup disconnect: %s", e)
        finally:
            self.client = None

    async def unpair_device(self) -> bool:
        """Remove BLE bonding/pairing for this device.

        This clears the bonding keys on the HA side, allowing fresh pairing
        on the next connection. Use this to fix AuthenticationFailed errors
        caused by mismatched bonding keys between adapters.

        Returns:
            True if unpair was successful, False otherwise
        """
        try:
            device_id = self._get_device_identifier()
            _LOGGER.info("[%s] Attempting to unpair device to clear bonding keys", device_id)
            _write_ble_diag_log(f"UNPAIR | {device_id} | Starting unpair process")
            # Reset circuit breaker so connection attempts resume after manual unpair
            self._bond_corrupt_cycle_count = 0
            self._bond_corrupt_stopped = False
            self._auto_recovery_attempts = 0

            # Need a connection to unpair
            if not self.client or not self.client.is_connected:
                # Try to connect first
                device = bluetooth.async_ble_device_from_address(self.hass, self.mac_address)
                if not device:
                    _LOGGER.error("[%s] Cannot unpair - device not found", device_id)
                    return False

                self.client = await establish_connection(BleakClientWithServiceCache, device, self.mac_address)

            # Call unpair - this disconnects and removes bonding
            await self.client.unpair()
            self.client = None
            self._was_connected = False

            # Clear auth failed tracking - we want fresh attempts
            self._auth_failed_adapters.clear()

            _LOGGER.info("[%s] Successfully unpaired device - bonding keys cleared", device_id)
            _write_ble_diag_log(f"UNPAIR | {device_id} | Successfully cleared bonding keys")
            return True

        except Exception as e:
            _LOGGER.error("[%s] Failed to unpair device: %s", self._get_device_identifier(), e)
            _write_ble_diag_log(f"UNPAIR | {self._get_device_identifier()} | Failed: {str(e)[:100]}")
            return False

    def _select_best_proxy_device(self):
        """Select the BLE device from the proxy with best RSSI signal.

        Returns:
            tuple: (device, rssi, source_name) or (None, None, None) if not found
        """
        try:
            # Check if the multi-scanner API is available (HA 2023.4+)
            if not hasattr(bluetooth, 'async_scanner_devices_by_address'):
                _write_ble_diag_log(f"PROXY_SELECT | {self.mac_address} | API not available (older HA)")
                self._available_proxies = []
                return None, None, None

            # Get all scanner/device pairs that see this address
            scanner_devices = bluetooth.async_scanner_devices_by_address(
                self.hass, self.mac_address, connectable=True
            )

            if not scanner_devices:
                _write_ble_diag_log(f"PROXY_SELECT | {self.mac_address} | No scanners found device")
                self._available_proxies = []
                return None, None, None

            best_device = None
            best_rssi = -999
            best_source = None
            fallback_device = None  # For excluded proxies (hci0 etc.)
            fallback_rssi = -999
            fallback_source = None
            available = []

            for scanner_device in scanner_devices:
                device = scanner_device.ble_device
                # Get advertisement data which contains RSSI
                adv = scanner_device.advertisement
                rssi = adv.rssi if adv else -100
                # BluetoothScannerDevice.scanner is a BaseHaScanner with source/name
                scanner = scanner_device.scanner
                source = scanner.source
                source_name = scanner.name if scanner.name else self._resolve_proxy_name(source)

                # Check if this proxy is in the excluded list
                is_excluded = any(
                    pattern.lower() in source.lower() or pattern.lower() in source_name.lower()
                    for pattern in EXCLUDED_PROXY_PATTERNS
                )

                # Check if this adapter recently failed with AuthenticationFailed.
                # NOTE: _auth_failed_adapters is keyed by source_name (friendly name,
                # e.g. "gl-s10-14a9f4 (88:57:21:14:A9:F6)") because _current_connection_source
                # stores source_name. Use source_name here for consistent lookup.
                auth_failed_recently = False
                if source_name in self._auth_failed_adapters:
                    failed_time = self._auth_failed_adapters[source_name]
                    # Use shorter cooldown during startup: bond mismatches are expected
                    # at startup and a 10-minute avoidance would leave the heater stranded.
                    cooldown = (
                        STARTUP_AUTH_FAILED_COOLDOWN
                        if self._is_in_startup_grace_period()
                        else self._auth_failed_cooldown
                    )
                    if (datetime.now() - failed_time).total_seconds() < cooldown:
                        auth_failed_recently = True
                    else:
                        # Cooldown expired, remove from failed list
                        del self._auth_failed_adapters[source_name]

                # Track all available options for diagnostics
                available.append({
                    'proxy': source_name,
                    'rssi': rssi,
                    'selected': False,
                    'excluded': is_excluded,
                    'auth_failed': auth_failed_recently
                })

                if auth_failed_recently:
                    _LOGGER.debug(
                        "[%s] Proxy option: %s (RSSI: %d dBm) [AUTH_FAILED - skipping]",
                        self.mac_address, source_name, rssi
                    )
                    # Skip this adapter entirely - it recently failed with AuthenticationFailed
                    continue
                elif is_excluded:
                    _LOGGER.debug(
                        "[%s] Proxy option: %s (RSSI: %d dBm) [EXCLUDED - fallback only]",
                        self.mac_address, source_name, rssi
                    )
                    # Track as fallback
                    if rssi > fallback_rssi:
                        fallback_rssi = rssi
                        fallback_device = device
                        fallback_source = source_name
                else:
                    _LOGGER.debug(
                        "[%s] Proxy option: %s (RSSI: %d dBm)",
                        self.mac_address, source_name, rssi
                    )
                    if rssi > best_rssi:
                        best_rssi = rssi
                        best_device = device
                        best_source = source_name

            # If no preferred proxy found, consider fallback (excluded proxy)
            if not best_device and fallback_device:
                if BLOCK_EXCLUDED_PROXIES_COMPLETELY:
                    # Never use excluded proxies - wait for ESP32 proxies to become available
                    _LOGGER.warning(
                        "[%s] No preferred proxy available. Excluded proxies blocked (BLOCK_EXCLUDED_PROXIES_COMPLETELY=True). "
                        "Waiting for ESP32 proxy. Fallback would be: %s (RSSI: %d dBm)",
                        self.mac_address, fallback_source, fallback_rssi
                    )
                    _write_ble_diag_log(
                        f"PROXY_BLOCKED | {self.mac_address} | "
                        f"Excluded proxy {fallback_source} blocked, waiting for ESP32 proxy"
                    )
                    # Don't use fallback - return None to wait
                else:
                    _LOGGER.warning(
                        "[%s] No preferred proxy available, using excluded fallback: %s (RSSI: %d dBm)",
                        self.mac_address, fallback_source, fallback_rssi
                    )
                    best_device = fallback_device
                    best_rssi = fallback_rssi
                    best_source = fallback_source

            # Mark the selected one
            for p in available:
                if p['proxy'] == best_source:
                    p['selected'] = True

            # Sort by RSSI (best first) for readable diagnostics
            self._available_proxies = sorted(available, key=lambda x: x['rssi'], reverse=True)

            if best_device:
                _LOGGER.info(
                    "[%s] Selected best proxy: %s (RSSI: %d dBm) from %d available",
                    self.mac_address, best_source, best_rssi, len(available)
                )

                # Write to diagnostic log with all proxy options
                proxy_list = ", ".join([f"{p['proxy']}:{p['rssi']}dBm" for p in self._available_proxies])
                _write_ble_diag_log(
                    f"PROXY_SELECT | {self.mac_address} | "
                    f"Selected: {best_source} ({best_rssi} dBm) | "
                    f"All options: [{proxy_list}]"
                )

            return best_device, best_rssi, best_source

        except Exception as e:
            _write_ble_diag_log(f"PROXY_SELECT | {self.mac_address} | ERROR: {str(e)[:100]}", "ERROR")
            self._available_proxies = []
            return None, None, None

    async def connect(self) -> None:
        """Establish connection to the device."""
        if await self._connect_lock.acquire():
            try:
                if self.client and self.client.is_connected:
                    return

                _LOGGER.debug("Finding device %s", self.mac_address)

                # Try smart proxy selection first (pick best RSSI)
                device, rssi, source = self._select_best_proxy_device()

                if device:
                    # Track the source we're attempting to connect through
                    self._current_connection_source = source

                    if rssi < MIN_RSSI_THRESHOLD:
                        _LOGGER.warning(
                            "[%s] Weak signal! Best available proxy %s has RSSI %d dBm (threshold: %d dBm). "
                            "Connection may be unstable.",
                            self.mac_address, source, rssi, MIN_RSSI_THRESHOLD
                        )
                        _write_ble_diag_log(
                            f"WEAK_SIGNAL | {self.mac_address} | "
                            f"Best proxy {source} has RSSI {rssi} dBm (threshold: {MIN_RSSI_THRESHOLD} dBm)"
                        )
                    else:
                        _LOGGER.info(
                            "[%s] Connecting via %s (RSSI: %d dBm)",
                            self.mac_address, source, rssi
                        )
                else:
                    # Fallback to default method if smart selection fails
                    _write_ble_diag_log(f"PROXY_SELECT | {self.mac_address} | Using default (no device from smart selection)")
                    device = bluetooth.async_ble_device_from_address(self.hass, self.mac_address)

                if not device:
                    self._log_connection_error("Device %s not found (BLE not discovered yet)", self.mac_address)
                    raise Exception(f"Device {self.mac_address} not found")

                # Use bleak-retry-connector
                _LOGGER.debug("Device [%s]: establishing connection", self.mac_address)
                self.client = await establish_connection(BleakClientWithServiceCache, device, self.mac_address)
                _LOGGER.debug("Device [%s]: connection established", self.mac_address)

                # If connected via excluded proxy (e.g., hci0 local adapter), skip pair() entirely.
                # Calling pair() via hci0 creates a BLE bond on hci0 AND the heater.
                # That heater bond then mismatches any future connection via an ESP32 proxy,
                # causing repeated "Insufficient authorization" (BOND_CORRUPT) failures.
                # Instead, disconnect immediately so the heater resumes advertising and the
                # ESP32 proxy can claim the connection and pair cleanly.
                if source and any(p.lower() in source.lower() for p in EXCLUDED_PROXY_PATTERNS):
                    _write_ble_diag_log(
                        f"EXCLUDED_PROXY_SKIP | {self.mac_address} | "
                        f"Skipping pair/reads via excluded proxy {source} - "
                        f"disconnecting to let ESP32 proxy connect"
                    )
                    _LOGGER.info(
                        "[%s] Connected via excluded proxy %s - skipping pair/reads and "
                        "disconnecting immediately so ESP32 proxy can bond",
                        self.mac_address, source
                    )
                    try:
                        await self.client.disconnect()
                    except Exception:
                        pass
                    self.client = None
                    raise Exception(
                        f"Excluded proxy {source} skipped (no pair/reads) - "
                        f"waiting for ESP32 proxy"
                    )

                # always pair to set encryption
                _LOGGER.debug("Pairing with device %s", self.mac_address)
                try:
                    await self.client.pair()
                    _LOGGER.debug("Paired device %s", self.mac_address)
                    # Reset consecutive pair() failure count for this proxy on success
                    if self._current_connection_source:
                        self._pair_fail_counts.pop(self._current_connection_source, None)
                    # Note: bond-corrupt circuit breaker is NOT reset here — pair() succeeding
                    # at the BLE level doesn't mean the heater accepted the bond. Reset happens
                    # below after the full connection is verified (Factory Reset ID + data reads).
                except Exception as pair_error:
                    # pair() failed (bond corruption or not in pairing mode).
                    # Try writing the stored Factory Reset ID directly — this is an
                    # app-level password that MAY work without a valid BLE bond.
                    # The ESPHome reference calls esp_ble_set_encryption() and then writes
                    # the Factory Reset ID — but encryption is async so the write might
                    # proceed on an unencrypted link. We test this here to find out.
                    # Track consecutive pair() failures per proxy — bond mismatch indicator.
                    # After N failures on the same proxy, trigger multi-proxy unpair
                    # proactively (before reads fail with Insufficient Authorization).
                    src = self._current_connection_source or "unknown"
                    self._pair_fail_counts[src] = self._pair_fail_counts.get(src, 0) + 1
                    fail_count = self._pair_fail_counts[src]
                    _write_ble_diag_log(
                        f"PAIR_FAIL | {self.mac_address} | Source: {src} | "
                        f"Consecutive failures: {fail_count}/{self._pair_fail_threshold}"
                    )
                    if fail_count >= self._pair_fail_threshold and not self._unpair_in_progress:
                        _write_ble_diag_log(
                            f"BOND_CORRUPT | {self.mac_address} | "
                            f"pair() failed {fail_count}x on {src} - triggering proactive multi-proxy unpair"
                        )
                        self._pair_fail_counts.pop(src, None)  # Reset before unpair
                        self._unpair_in_progress = True
                        self.hass.async_create_task(self._auto_unpair_on_auth_error())

                    fallback_id = await self.read_device_info()
                    if fallback_id is not None:
                        _LOGGER.warning(
                            "[%s] BLE pair() failed (%s) - attempting Factory Reset ID auth",
                            self.mac_address, str(pair_error)[:80]
                        )
                        factory_reset_auth_ok = False
                        last_id_err = None

                        # Attempt A: Try IMMEDIATELY on current connection.
                        # Right after pair() timeout the ACL link may still be alive.
                        # If the characteristic allows unencrypted writes, this succeeds.
                        # The exact error here tells us whether encryption is required.
                        if self.client and self.client.is_connected:
                            try:
                                await self.write_factory_reset_id(fallback_id)
                                factory_reset_auth_ok = True
                                _LOGGER.info(
                                    "[%s] Factory Reset ID auth succeeded on post-pair() connection",
                                    self.mac_address
                                )
                                _write_ble_diag_log(
                                    f"FACTORY_RESET_AUTH | {self.mac_address} | "
                                    f"Recovered on immediate write after pair() failure: {str(pair_error)[:60]}"
                                )
                            except Exception as id_err:
                                last_id_err = id_err
                                _write_ble_diag_log(
                                    f"FACTORY_RESET_IMMEDIATE | {self.mac_address} | "
                                    f"Immediate write failed ({str(id_err)[:100]}) - "
                                    f"will try reconnect"
                                )

                        if not factory_reset_auth_ok:
                            # Attempt B: If ACL dropped after pair() failure, reconnect
                            # (without calling pair()) and try the write again.
                            if not (self.client and self.client.is_connected):
                                try:
                                    reconnect_device, _, _ = self._select_best_proxy_device()
                                    if reconnect_device:
                                        self.client = await establish_connection(
                                            BleakClientWithServiceCache, reconnect_device, self.mac_address
                                        )
                                        _LOGGER.debug(
                                            "[%s] Re-connected for Factory Reset ID fallback attempt",
                                            self.mac_address
                                        )
                                except Exception as reconnect_err:
                                    _LOGGER.debug(
                                        "[%s] Reconnect for Factory Reset ID fallback failed: %s",
                                        self.mac_address, str(reconnect_err)[:60]
                                    )
                                    self.client = None
                            # Give BLE stack time to settle
                            await asyncio.sleep(1.5)
                            for attempt in range(3):
                                if not (self.client and self.client.is_connected):
                                    _LOGGER.debug(
                                        "[%s] Factory Reset ID auth aborted - no connection (attempt %d)",
                                        self.mac_address, attempt + 1
                                    )
                                    break
                                try:
                                    await self.write_factory_reset_id(fallback_id)
                                    _LOGGER.info(
                                        "[%s] Factory Reset ID auth succeeded (attempt %d) - recovered without sync button",
                                        self.mac_address, attempt + 1
                                    )
                                    _write_ble_diag_log(
                                        f"FACTORY_RESET_AUTH | {self.mac_address} | "
                                        f"Recovered without sync button (attempt {attempt + 1}) "
                                        f"after pair() failure: {str(pair_error)[:60]}"
                                    )
                                    factory_reset_auth_ok = True
                                    last_id_err = None
                                    break  # Success!
                                except Exception as id_err:
                                    last_id_err = id_err
                                    _LOGGER.debug(
                                        "[%s] Factory Reset ID auth attempt %d failed: %s",
                                        self.mac_address, attempt + 1, str(id_err)[:80]
                                    )
                                    if attempt < 2:
                                        await asyncio.sleep(2.0)

                        if not factory_reset_auth_ok:
                            # Fallback didn't succeed — either write failed or connection dropped.
                            # Raise original pair error so setup enters degraded mode.
                            if last_id_err is not None:
                                _LOGGER.warning(
                                    "[%s] Factory Reset ID auth failed (%s) - sync button required",
                                    self.mac_address, str(last_id_err)[:100]
                                )
                            raise pair_error
                    else:
                        raise

                # Check storage first
                stored_id = await self.read_device_info()
                
                if stored_id is None:
                    # No stored ID, need to get factory_reset_id from device
                    _LOGGER.info("No stored Factory Reset ID found, attempting pairing...")
                        
                    # Get Factory Reset ID from device
                    try:
                        device_id = await self.read_factory_reset_id()
                        if device_id:
                            _LOGGER.info("Got Factory Reset ID from device")
                            await self.write_device_info(self.mac_address, device_id)
                            stored_id = device_id
                        else:
                            raise Exception("Could not get Factory Reset ID from device")
                    except Exception as e:
                        _LOGGER.error("Error reading Factory Reset ID from device: %s", e)
                        raise
                
                # Write Factory Reset ID to device
                await self.write_factory_reset_id(stored_id)
                
                # Read and store model number and device name after successful connection
                self.model_number = await self.read_model_number()
                self.device_name = await self.read_device_name()

                # Track successful connection/reconnection
                self._track_reconnection()

                # Full connection succeeded — reset pair() failure count for this proxy
                if self._current_connection_source:
                    self._pair_fail_counts.pop(self._current_connection_source, None)

                # Reset bond-corrupt circuit breaker — heater accepted Factory Reset ID
                # and responded to data reads, so the bond is genuinely clean.
                # (Not reset on pair() success alone — pair() can succeed at the BLE level
                # while the heater still rejects GATT reads with Insufficient Authorization.)
                if self._bond_corrupt_cycle_count > 0 or self._bond_corrupt_stopped:
                    self._bond_corrupt_cycle_count = 0
                    self._bond_corrupt_stopped = False
                    self._auto_recovery_attempts = 0  # Allow future auto-recovery if needed
                    _write_ble_diag_log(
                        f"BOND_CORRUPT | {self.mac_address} | Circuit breaker reset — full connection verified"
                    )
                    try:
                        self.hass.async_create_task(
                            self.hass.services.async_call(
                                "persistent_notification",
                                "dismiss",
                                {"notification_id": f"ensto_bond_{self.mac_address.replace(':', '_')}"},
                            )
                        )
                    except Exception:
                        pass

                # Clear auth_failed tracking for this source since it worked
                if self._current_connection_source and self._current_connection_source in self._auth_failed_adapters:
                    del self._auth_failed_adapters[self._current_connection_source]

                # Save actual connection proxy before clearing (for accurate sensor reporting)
                if self._current_connection_source:
                    self._actual_connection_proxy = self._current_connection_source
                    self._actual_connection_rssi = rssi
                    _write_ble_diag_log(
                        f"CONNECTED | {self.mac_address} | "
                        f"Actual proxy: {self._actual_connection_proxy} ({self._actual_connection_rssi} dBm)"
                    )
                self._current_connection_source = None

                _LOGGER.info("Successfully verified Factory Reset ID and read model number")

            except Exception as e:
                error_str = str(e)
                self._log_connection_error("Failed to connect: %s", error_str)

                # Track AuthenticationFailed errors per adapter
                if "AuthenticationFailed" in error_str or "Authentication Failed" in error_str:
                    failed_source = self._current_connection_source
                    if failed_source:
                        self._auth_failed_adapters[failed_source] = datetime.now()
                        effective_cooldown = (
                            STARTUP_AUTH_FAILED_COOLDOWN
                            if self._is_in_startup_grace_period()
                            else self._auth_failed_cooldown
                        )
                        _write_ble_diag_log(
                            f"AUTH_FAILED | {self.mac_address} | Source: {failed_source} | "
                            f"Will avoid this adapter for {effective_cooldown}s"
                        )
                        # Press the proxy's NVS bond erase button so the stale bond
                        # is gone before the cooldown expires and we retry via this proxy.
                        # Skip during startup grace period: the proxy is already fresh after
                        # restart, and erasing NVS at startup would destroy bonds for other
                        # heaters that just successfully paired via the same proxy.
                        if not self._is_in_startup_grace_period():
                            for pattern, entity_id in PROXY_NVS_ERASE_BUTTONS.items():
                                if pattern.lower() in failed_source.lower():
                                    _write_ble_diag_log(
                                        f"AUTH_FAILED | {self.mac_address} | "
                                        f"Erasing NVS bonds on {failed_source} via {entity_id}"
                                    )
                                    try:
                                        self.hass.async_create_task(
                                            self.hass.services.async_call(
                                                "button", "press",
                                                {"entity_id": entity_id},
                                            )
                                        )
                                    except Exception:
                                        pass
                                    break

                self._current_connection_source = None
                self.client = None
                raise
            finally:
                self._connect_lock.release()
        else:
            raise Exception("Already connecting")

    async def ensure_connection(self) -> None:
        """Ensure that we have a connection to the device.

        Also checks connection quality and reconnects through better proxy if available.
        """
        # Don't reconnect while an auto-unpair is in progress — it controls self.client
        if self._unpair_in_progress:
            return
        # Circuit breaker: if bond-corrupt loop was detected, stop hammering the heater
        if self._bond_corrupt_stopped:
            now = datetime.now()
            elapsed_min = (now - self._bond_corrupt_stopped_at).total_seconds() / 60
            if elapsed_min < BOND_CORRUPT_BACKOFF_MINUTES:
                return  # Silent — don't spam the log every 2 minutes
            # Backoff expired — reset and give one more try
            self._bond_corrupt_stopped = False
            self._bond_corrupt_cycle_count = 0
            _write_ble_diag_log(
                f"BOND_CORRUPT | {self._get_device_identifier()} | "
                f"Circuit breaker backoff expired — resuming connection attempts"
            )
        if not self.client or not self.client.is_connected:
            await self.connect()
        else:
            # Already connected - check if we should reconnect through better proxy
            await self.check_and_improve_connection()

    async def write_device_info(self, device_address: str, factory_reset_id: int) -> None:
        """Write device info to Home Assistant storage."""
        await self.storage_manager.async_save_device_data(device_address, factory_reset_id)

    async def read_device_info(self) -> Optional[int]:
        """Read device info from Home Assistant storage."""
        device_data = await self.storage_manager.async_load_device_data(self.mac_address)
        if device_data:
            return device_data.get("factory_reset_id")
        return None

    def find_ensto_devices(self):
        """Scan and find Ensto devices with manufacturer 0x2806 (big endian)."""
        discovered_devices = {}
        
        for discovery_info in bluetooth.async_discovered_service_info(self.hass):
            advertisement_data = discovery_info.advertisement
            if (advertisement_data and
                advertisement_data.manufacturer_data and
                MANUFACTURER_ID in advertisement_data.manufacturer_data):
                discovered_devices[discovery_info.address] = (discovery_info, advertisement_data)
        
        return discovered_devices

    def find_devices_in_pairing_mode(self):
        """Find BLE devices that are in pairing mode (PAIRINGFLAG=1)."""
        ensto_devices = self.find_ensto_devices()
        
        pairing_devices = {}
        for addr, (discovery_info, adv) in ensto_devices.items():
            try:
                service_info = bluetooth.async_last_service_info(self.hass, addr)
                fields = service_info.manufacturer_data[MANUFACTURER_ID].decode('ascii').split(';')
                if len(fields) >= 2 and fields[1] == "1":
                    _LOGGER.info("Device %s address %s is in pairing mode", discovery_info.name, discovery_info.address)
                    pairing_devices[addr] = (discovery_info, adv)
                else:
                    _LOGGER.debug("Device %s address %s is NOT in pairing mode", discovery_info.name, discovery_info.address)

            except Exception as e:
                _LOGGER.error("Error parsing manufacturer data: %s", e)
                
        return pairing_devices

    async def read_factory_reset_id(self) -> Optional[int]:
        """Read Factory Reset ID from the BLE device."""
        try:
            data = await self.client.read_gatt_char(FACTORY_RESET_ID_UUID)
            factory_reset_id = int.from_bytes(data[:4], byteorder="little")
            return factory_reset_id
        except Exception as e:
            raise Exception(f"Failed to read factory reset ID: {e}")

    async def write_factory_reset_id(self, factory_reset_id: int) -> None:
        """Write the Factory Reset ID to the BLE device."""
        try:
            id_bytes = factory_reset_id.to_bytes(4, byteorder="little")
            await self.client.write_gatt_char(FACTORY_RESET_ID_UUID, id_bytes)
        except Exception as e:
            raise Exception(f"Failed to write factory reset ID: {e}")

    def is_in_pairing_mode(self) -> bool:
        """Check if this heater is currently advertising PAIRINGFLAG=1.

        The Ensto heater sets PAIRINGFLAG=1 in its BLE advertisement manufacturer
        data when the sync button is pressed. This can be detected without connecting,
        using HA's cached BLE advertisement data.

        Returns:
            True if heater is in pairing mode (sync button was pressed recently)
        """
        try:
            service_info = bluetooth.async_last_service_info(self.hass, self.mac_address)
            if not service_info:
                return False
            mfr_data = service_info.advertisement.manufacturer_data if service_info.advertisement else None
            if not mfr_data:
                return False
            raw = mfr_data.get(MANUFACTURER_ID)
            if not raw:
                return False
            fields = raw.decode('ascii', errors='ignore').split(';')
            return len(fields) >= 2 and fields[1] == "1"
        except Exception as e:
            _LOGGER.debug("[%s] Error checking pairing mode: %s", self.mac_address, e)
            return False

    async def read_split_characteristic(self, characteristic_uuid: str) -> bytes:
        """
        Read BLE characteristic data that uses split format.
        
        Args:
            characteristic_uuid: UUID of the characteristic to read
            
        Returns:
            bytes: Combined data from all split packets
            
        Raises:
            BleakError: If there's an error reading the characteristic
        """
        await self.ensure_connection()
        
        combined_data = bytearray()
        more_data = True
        max_packets = 50
        packet_count = 0

        try:
            while more_data:
                # Read next packet
                packet = await self.client.read_gatt_char(characteristic_uuid)

                if not packet or len(packet) < 1:
                    break

                header = packet[0]
                data = packet[1:]

                # Add data portion to combined data
                combined_data.extend(data)

                # Check if this was the last packet (0x40 bit set in header)
                if header & 0x40:
                    more_data = False

                packet_count += 1
                if packet_count >= max_packets:
                    _LOGGER.error(
                        "read_split_characteristic: exceeded %d packets for %s, aborting",
                        max_packets, characteristic_uuid
                    )
                    break
                    
            # Remove padding bytes (zeros from the end)
            return bytes(combined_data).rstrip(b'\x00')
            
        except BleakError as e:
            self._log_ble_error("reading characteristic", e)
            self._handle_connection_lost(str(e), "reading characteristic")
            raise

    def parse_real_time_indication(self, data: bytes) -> dict:
        """
        Parse real time indication data packet.
        
        Data format:
        BYTE[0-1]: Target temperature (uint16_t, 50-500 scaled to 5.0-50.0)
        BYTE[2]: Temperature setting % (uint8_t, 0-100)
        BYTE[3-4]: Room temperature (int16_t, -50 to 350 scaled to -5.0 to 35.0)
        BYTE[5-6]: Floor temperature (int16_t, -50 to 500 scaled to -5.0 to 50.0)
        BYTE[7]: Active relay state (0=off, 1=on)
        BYTE[8-11]: Alarm code
        BYTE[12]: Active mode (1=manual, 2=calendar, 3=vacation)
        BYTE[13]: Active heating mode
        BYTE[14]: Boost mode (0=disabled, 1=enabled)
        BYTE[15-16]: Boost setpoint minutes
        BYTE[17-18]: Boost remaining minutes
        BYTE[19]: Potentiometer absolute % value (0-100)
        """
        if not data or len(data) < 20:
            _LOGGER.error("Invalid data length: %s", len(data) if data else 0)
            return {}

        try:
            # Target temperature (uint16, scaled)
            target_temp = int.from_bytes(data[0:2], byteorder='little') / 10
            
            # Temperature setting percentage
            temp_setting_percent = data[2]
            
            # Room temperature (int16, scaled)
            room_temp = int.from_bytes(data[3:5], byteorder='little', signed=True) / 10
            
            # Floor temperature (int16, scaled)
            floor_temp = int.from_bytes(data[5:7], byteorder='little', signed=True) / 10
            
            # Active relay state
            relay_active = bool(data[7])
            
            # Parse alarm codes (first 2 bytes only, as others are reserved)
            alarm_bytes = data[8:10]
            active_alarms = []
            
            # Parse each byte and its corresponding error codes
            error_code_maps = [ERROR_CODES_BYTE0, ERROR_CODES_BYTE1]
            for byte_idx, error_map in enumerate(error_code_maps):
                byte_value = alarm_bytes[byte_idx]
                for bit_mask, error_msg in error_map.items():
                    if byte_value & bit_mask:
                        active_alarms.append(error_msg)
            
            # Store both raw code and parsed alarms
            alarm_code = int.from_bytes(alarm_bytes, byteorder='little')

            # Active modes
            active_mode = ACTIVE_MODES.get(data[12], "Unknown")

            # Active heating mode
            heating_mode = MODE_MAP.get(data[13], "Unknown")

            # Boost settings
            boost_enabled = bool(data[14])
            boost_setpoint = int.from_bytes(data[15:17], byteorder='little')
            boost_remaining = int.from_bytes(data[17:19], byteorder='little')
            
            # Potentiometer value
            potentiometer_value = data[19]
            
            return {
                "target_temperature": target_temp,
                "temperature_setting_percent": temp_setting_percent,
                "room_temperature": room_temp,
                "floor_temperature": floor_temp,
                "relay_active": relay_active,
                "alarm_code": alarm_code,
                "active_alarms": active_alarms,
                "active_mode": active_mode,
                "heating_mode": heating_mode,
                "boost_enabled": boost_enabled,
                "boost_setpoint_minutes": boost_setpoint,
                "boost_remaining_minutes": boost_remaining,
                "potentiometer_value": potentiometer_value
            }
        except Exception as e:
            _LOGGER.error("Error parsing real time indication: %s", e)
            return {}

    async def read_model_number(self) -> Optional[str]:
        """Read model number via GATT characteristic."""
        try:
            if not self.client or not self.client.is_connected:
                return None
                
            # Read the raw bytes
            model_number_raw = await self.client.read_gatt_char(MODEL_NUMBER_UUID)

            # Decode using UTF-8
            model_number = model_number_raw.decode('utf-8')
            return model_number
            
        except BleakError as e:
            _LOGGER.error("BLE error reading model number: %s", e)
            self._handle_connection_lost(str(e))
            return None
            
        except Exception as e:
            _LOGGER.error("Failed to read model number: %s", e)
            return None

    async def set_heating_mode(self, mode: int) -> None:
        """Set heating mode."""
        try:
            await self.write_heating_mode(mode)
        except Exception as e:
            _LOGGER.error("Failed to set heating mode: %s", e)

    async def set_adaptive_temp_control(self, enabled: bool) -> None:
        """Set adaptive temperature control."""
        try:
            await self.write_adaptive_temp_control(enabled)
        except Exception as e:
            _LOGGER.error("Failed to set adaptive temperature control: %s", e)

    async def read_boost(self) -> dict:
        """Read boost configuration from device."""
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return None

            # Read raw data from device
            data = await self.client.read_gatt_char(BOOST_UUID)

            # Parse data
            enabled = bool(data[0])  # First byte is enable flag
            
            # Parse temperature offset (bytes 1-2 as signed int16)
            # Convert from raw value (2150 = 21.5 degrees)
            offset_raw = int.from_bytes(data[1:3], byteorder='little', signed=True)
            offset_degrees = offset_raw / 100.0
            
            # Parse percentage offset (byte 3)
            # Convert percentage offset byte to signed int (range -128 to 127)
            offset_percentage = int.from_bytes([data[3]], byteorder='little', signed=True)
            
            # Parse time setpoint (bytes 4-5 as unsigned int16)
            setpoint_minutes = int.from_bytes(data[4:6], byteorder='little')
            
            # Parse remaining time (bytes 6-7 as unsigned int16)
            remaining_minutes = int.from_bytes(data[6:8], byteorder='little')

            return {
                'enabled': enabled,
                'offset_degrees': offset_degrees,
                'offset_percentage': offset_percentage,
                'setpoint_minutes': setpoint_minutes,
                'remaining_minutes': remaining_minutes
            }

        except BleakError as e:
            self._log_ble_error("reading boost config", e)
            self._handle_connection_lost(str(e), "reading boost config")
            return None

        except Exception as e:
            self._log_connection_error("Failed to read boost config: %s", e)
            return None

    async def write_boost(self, enabled: bool, offset_degrees: float, offset_percentage: int, duration_minutes: int) -> bool:
        """Write boost configuration to device."""
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return False

            # Validate input values
            if not (-20 <= offset_degrees <= 20):
                raise ValueError("Temperature offset must be between -20 and 20 degrees")
            if not (-100 <= offset_percentage <= 100):
                raise ValueError("Percentage offset must be between -100 and 100")
            if not (0 <= duration_minutes <= 65535):  # max value for uint16
                raise ValueError("Duration must be between 0 and 65535 minutes")

            # Convert temperature to raw value (multiply by 100)
            # e.g., 21.5 degrees becomes 2150
            offset_raw = int(offset_degrees * 100)

            # Create data packet (8 bytes)
            data = bytearray(8)
            data[0] = 1 if enabled else 0  # Enable/disable flag
            
            # Temperature offset as signed int16
            data[1:3] = offset_raw.to_bytes(2, byteorder='little', signed=True)
            
            # Percentage offset
            # Convert percentage offset to signed int8
            data[3] = offset_percentage.to_bytes(1, byteorder='little', signed=True)[0]
            
            # Duration setpoint as unsigned int16
            data[4:6] = duration_minutes.to_bytes(2, byteorder='little')
            
            # Remaining time bytes are left as 0
            data[6:8] = (0).to_bytes(2, byteorder='little')
            
            # Write to device
            await self.client.write_gatt_char(BOOST_UUID, data, response=True)
            return True

        except BleakError as e:
            _LOGGER.error("BLE error writing boost config: %s", e)
            self._handle_connection_lost(str(e))
            return False
            
        except Exception as e:
            _LOGGER.error("Failed to write boost config: %s", e)
            return False

    async def read_heating_mode(self) -> dict:
        """Read heating mode configuration from device."""
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return None

            # Read raw data from device
            data = await self.client.read_gatt_char(HEATING_MODE_UUID)

            # Get mode number from first byte
            mode_number = data[0]
            mode_name = MODE_MAP.get(mode_number, "Unknown")

            return {
                'mode_number': mode_number,
                'mode_name': mode_name
            }

        except BleakError as e:
            self._log_ble_error("reading heating mode", e)
            self._handle_connection_lost(str(e), "reading heating mode")
            return None

        except Exception as e:
            self._log_connection_error("Failed to read heating mode: %s", e)
            return None

    async def write_heating_mode(self, mode: int) -> bool:
        """Write heating mode configuration to device."""
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return False

            # Validate input mode
            if mode not in MODE_MAP:
                raise ValueError(
                    "Invalid mode. Must be: "
                    "1 (Floor), 2 (Room), 3 (Combination), "
                    "4 (Power), or 5 (Force Control)"
                )

            # Pack data - just a single byte
            data = bytes([mode])
            
            # Write to device
            await self.client.write_gatt_char(HEATING_MODE_UUID, data, response=True)
            return True

        except BleakError as e:
            _LOGGER.error("BLE error writing heating mode: %s", e)
            self._handle_connection_lost(str(e))
            return False
        
        except Exception as e:
            _LOGGER.error("Failed to write heating mode: %s", e)
            return False

    async def read_adaptive_temp_control(self) -> dict:
        """Read adaptive temperature control setting from device."""
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return None

            # Read raw data from device
            data = await self.client.read_gatt_char(ADAPTIVE_TEMPERATURE_CONTROL_UUID)

            # Parse first byte as boolean
            enabled = bool(data[0])

            return {
                'enabled': enabled
            }

        except BleakError as e:
            self._log_ble_error("reading adaptive temperature control", e)
            self._handle_connection_lost(str(e), "reading adaptive temperature control")
            return None

        except Exception as e:
            self._log_connection_error("Failed to read adaptive temperature control: %s", e)
            return None

    async def write_adaptive_temp_control(self, enabled: bool) -> bool:
        """Write adaptive temperature control setting to device."""
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return False

            # Create single byte data
            data = bytes([1 if enabled else 0])
            
            # Write to device
            await self.client.write_gatt_char(ADAPTIVE_TEMPERATURE_CONTROL_UUID, data, response=True)
            return True

        except BleakError as e:
            _LOGGER.error("BLE error writing adaptive temperature control: %s", e)
            self._handle_connection_lost(str(e))
            return False
        
        except Exception as e:
            _LOGGER.error("Failed to write adaptive temperature control: %s", e)
            return False

    async def read_device_name(self) -> Optional[str]:
        """
        Read device name via GATT characteristic.
        
        Returns:
            str - Device name if successful, None if failed or device is unnamed
        """
        try:
            if not self.client or not self.client.is_connected:
                return None
                
            # Read the raw bytes
            raw_data = await self.client.read_gatt_char(DEVICE_NAME_UUID)
            
            # Skip first byte and strip null bytes
            name_bytes = raw_data[1:].split(b'\x00')[0]
            
            # If no actual name data, return None
            if not name_bytes:
                return None
                
            # Decode using UTF-8 to handle Nordic characters
            device_name = name_bytes.decode('utf-8')
            return device_name

        except BleakError as e:
            _LOGGER.error("BLE error reading device name: %s", e)
            self._handle_connection_lost(str(e))
            return None
        
        except Exception as e:
            _LOGGER.error("Failed to read device name: %s", e)
            return None

    async def write_split_characteristic(self, characteristic_uuid: str, data: bytes) -> bool:
        """
        Write BLE characteristic data that needs to be split into multiple packets.
        """
        await self.ensure_connection()
        
        try:
            # Get MTU size and calculate max chunk size
            mtu_size = self.client.mtu_size
            _LOGGER.debug("Current MTU size: %s", mtu_size)
            mtu_size - 3  # Reserve 3 bytes for ATT header
            
            # Calculate chunk size to ensure at least 2 packets
            chunk_size = len(data) // 2 + (len(data) % 2)  # Force split into two chunks
            
            # Calculate how many chunks we need
            total_chunks = 2  # Force minimum of 2 chunks
            
            for current_chunk in range(total_chunks):
                # Calculate start and end positions for this chunk's data
                start_pos = current_chunk * chunk_size
                end_pos = min(start_pos + chunk_size, len(data))
                chunk_data = data[start_pos:end_pos]
                
                # Create header byte:
                if current_chunk == 0:
                    # First packet: header is just sequence number (0)
                    header = 0x80
                else:
                    # Last packet: 0x40 bit set but sequence number stays 0
                    header = 0x40
                
                # Combine header and data
                packet = bytearray([header]) + chunk_data
                
                # Debug log for each packet
                _LOGGER.debug(
                    f"Writing chunk {current_chunk + 1}/{total_chunks}:"
                    f"\nHeader: 0x{header:02x}"
                    f"\nChunk data (bytes): {chunk_data.hex()}"
                    f"\nFull packet (bytes): {packet.hex()}"
                )
                
                # Write the packet
                await self.client.write_gatt_char(characteristic_uuid, packet, response=True)
                
                # Small delay between packets
                await asyncio.sleep(0.1)
            
            return True
            
        except BleakError as e:
            _LOGGER.error("Error writing characteristic: %s", e)
            self._handle_connection_lost(str(e))
            raise

    async def read_date_and_time(self) -> dict:
        """Read date and time from device in UTC.

        Returns:
            dict: UTC time components with keys:
                year (int): Full year (e.g. 2024)
                month (int): Month (1-12)
                day (int): Day of month (1-31) 
                hour (int): Hour (0-23)
                minute (int): Minute (0-59)
                second (int): Second (0-59)
            None: If read fails
        """
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return None

            # Read raw data from device
            data = await self.client.read_gatt_char(DATE_AND_TIME_UUID)

            # Ensure input is the correct length
            if len(data) != 7:
                _LOGGER.error("Device timestamp must be 7 bytes long.")
                return None
            
            # Extract individual bytes
            year = int.from_bytes(data[0:2], byteorder="little")
            month = data[2]
            date = data[3]
            hour = data[4]
            minute = data[5]
            second = data[6]

            return {
                "year": year,
                "month": month,
                "day": date,
                "hour": hour,
                "minute": minute,
                "second": second
            }

        except BleakError as e:
            _LOGGER.error("BLE error reading date and time from device: %s", e)
            self._handle_connection_lost(str(e))
            return None
        
        except Exception as e:
            _LOGGER.error("Failed to read date and time from device: %s", e)
            return None

    async def write_date_and_time(self, year: int, month: int, day: int, hour: int, minute: int, second: int) -> bool:
        """Write date and time to device.
        
        All time values must be in UTC as the device internally operates in UTC time 
        and handles DST/timezone conversions based on its settings.
        
        Args:
            year: UTC year (0-9999)
            month: UTC month (1-12)
            day: UTC day (1-31)
            hour: UTC hour (0-23)
            minute: UTC minute (0-59)
            second: UTC second (0-59)
            
        Returns:
            bool: True if successful, False if failed
            
        Note:
            Device specification 2.2.1: MCU operates in UTC, data collection is 
            maintained with UTC timestamps. All timestamps must be in UTC regardless 
            of the device's timezone settings.
        """
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return False

            # Validate input values
            if not (0 <= year <= 9999):
                _LOGGER.error("Invalid UTC year: %s", year)
                return False
            if not (1 <= month <= 12):
                _LOGGER.error("Invalid UTC month: %s", month)
                return False
            if not (1 <= day <= 31):
                _LOGGER.error("Invalid UTC day: %s", day)
                return False
            if not (0 <= hour <= 23):
                _LOGGER.error("Invalid UTC hour: %s", hour)
                return False
            if not (0 <= minute <= 59):
                _LOGGER.error("Invalid UTC minute: %s", minute)
                return False
            if not (0 <= second <= 59):
                _LOGGER.error("Invalid UTC second: %s", second)
                return False

            _LOGGER.debug(
                "Writing UTC time to %s for %s: %04d-%02d-%02d %02d:%02d:%02d",
                self.device_name or "Unknown Device",
                self.mac_address,
                year, month, day, hour, minute, second
            )

            # Construct byte array according to device spec 2.2.2:
            # BYTE[0-1]: year as uint16_t
            # BYTE[2]: month 1-12
            # BYTE[3]: date 1-31
            # BYTE[4]: hour 0-23
            # BYTE[5]: minute 0-59
            # BYTE[6]: second 0-59
            year_bytes = year.to_bytes(2, byteorder="little")
            data = bytearray([
                year_bytes[0],    # First byte of year
                year_bytes[1],    # Second byte of year
                month,            # Month
                day,              # Day
                hour,             # Hour
                minute,           # Minute
                second            # Second
            ])

            # Write to device
            await self.client.write_gatt_char(DATE_AND_TIME_UUID, data, response=True)
            return True

        except BleakError as e:
            _LOGGER.error("BLE error writing UTC time to device: %s", e)
            self._handle_connection_lost(str(e))
            return False
        
        except Exception as e:
            _LOGGER.error("Failed to write UTC time to device: %s", e)
            return False

    async def read_daylight_saving(self) -> dict:
        """Read daylight saving configuration from device.
        
        Returns:
            dict: Configuration with keys:
                enabled (bool): DST enabled/disabled
                winter_to_summer_offset (int): Offset in minutes for winter->summer transition
                summer_to_winter_offset (int): Offset in minutes for summer->winter transition
                timezone_offset (int): Base timezone offset in minutes from UTC
            None: If read fails
        """
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return None

            # Read raw data from device
            data = await self.client.read_gatt_char(DAYLIGHT_SAVING_UUID)

            # Parse data
            enabled = bool(data[0])
            # bytes 2-3: winter->summer offset (signed int16)
            winter_to_summer = int.from_bytes(data[2:4], byteorder='little', signed=True)
            # bytes 4-5: summer->winter offset (signed int16)
            summer_to_winter = int.from_bytes(data[4:6], byteorder='little', signed=True)
            # bytes 6-7: timezone offset in minutes (signed int16)
            timezone_offset = int.from_bytes(data[6:8], byteorder='little', signed=True)

            return {
                'enabled': enabled,
                'winter_to_summer_offset': winter_to_summer,
                'summer_to_winter_offset': summer_to_winter,
                'timezone_offset': timezone_offset
            }

        except BleakError as e:
            self._log_ble_error("reading daylight saving config", e)
            self._handle_connection_lost(str(e), "reading daylight saving config")
            return None

        except Exception as e:
            self._log_connection_error("Failed to read daylight saving config: %s", e)
            return None

    async def write_daylight_saving(
        self,
        enabled: bool,
        winter_to_summer: int,
        summer_to_winter: int,
        timezone_offset: int
    ) -> bool:
        """Write daylight saving configuration to device.
        
        According to protocol specification (chapter 2.2.3), device needs proper timezone
        and DST settings to handle local time display correctly.
        
        Args:
            enabled: Enable/disable daylight saving
            winter_to_summer: Offset in minutes for winter to summer transition (default 60 = 1h)
            summer_to_winter: Offset in minutes for summer to winter transition (default 60 = 1h)
            timezone_offset: Base timezone offset in minutes (default 120 = UTC+2 for Finland)
            
        Note: 
            For Finland (EET/EEST):
            - timezone_offset should be 120 (UTC+2)
            - DST changes are 1h (60 minutes)
            - Device adds the DST offset automatically when enabled
        """
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return False

            data = bytearray(8)
            data[0] = 1 if enabled else 0  # Enable/disable flag
            data[1] = 0  # Reserved byte
            
            # Winter->summer offset (1h = 60 minutes)
            data[2:4] = winter_to_summer.to_bytes(2, byteorder='little', signed=True)
            
            # Summer->winter offset (1h = 60 minutes)
            data[4:6] = summer_to_winter.to_bytes(2, byteorder='little', signed=True)
            
            # Timezone offset (UTC+2 = 120 minutes for Finland)
            data[6:8] = timezone_offset.to_bytes(2, byteorder='little', signed=True)

            await self.client.write_gatt_char(DAYLIGHT_SAVING_UUID, data, response=True)
            _LOGGER.debug(
                "Wrote DST config to %s for %s: enabled=%s, timezone=%d min",
                self.device_name or "Unknown Device", 
                self.mac_address,
                enabled, timezone_offset
            )
            return True

        except BleakError as e:
            _LOGGER.error("BLE error writing daylight saving config: %s", e)
            self._handle_connection_lost(str(e))
            return False
        
        except Exception as e:
            _LOGGER.error("Failed to write daylight saving config: %s", e)
            return False

    async def read_floor_limits(self) -> Optional[dict]:
        """Read floor temperature limits from device.
             
        Returns:
            dict with keys:
                low_value: Min floor temp in °C (range 5-42)
                high_value: Max floor temp in °C (range 13-50)
            None if read fails
        """
        try:
            if not self.client or not self.client.is_connected:
                return None
            data = await self.client.read_gatt_char(FLOOR_LIMITS_UUID)
            if not data or len(data) != 4:
                return None
                   
            return {
                'low_value': int.from_bytes(data[0:2], byteorder='little') / 100,
                'high_value': int.from_bytes(data[2:4], byteorder='little') / 100
            }

        except BleakError as e:
            _LOGGER.error("BLE error reading floor limits: %s", e)
            self._handle_connection_lost(str(e))
            return None
        
        except Exception as e:
            _LOGGER.error("Failed to read floor limits: %s", e)
            return None

    async def write_floor_limits(self, low_value: float, high_value: float) -> bool:
        """Write floor temperature limits to device.

        Args:
            low_value: Min floor temp in °C (5-42)
            high_value: Max floor temp in °C (13-50)

        Returns:
            True if write successful, False otherwise

        Note:
            - Min must be at least 8°C lower than max
            - Used only in combination mode (mode 3)
            - Min absolute value: 5°C
            - Max absolute value: 50°C
        """
        try:
            # Input validation
            if not (5 <= low_value <= 42):
                _LOGGER.error("Min floor temp must be between 5-42°C")
                return False
                  
            if not (13 <= high_value <= 50):
                _LOGGER.error("Max floor temp must be between 13-50°C")
                return False
                  
            if high_value - low_value < 8:
                _LOGGER.error("Min must be at least 8°C lower than max")
                return False
                   
            data = bytearray(4)
            low_raw = int(low_value * 100)
            high_raw = int(high_value * 100)
            data[0:2] = low_raw.to_bytes(2, byteorder='little')
            data[2:4] = high_raw.to_bytes(2, byteorder='little')
               
            await self.client.write_gatt_char(FLOOR_LIMITS_UUID, data)
            _LOGGER.debug(
                "Floor limits written successfully: min=%.1f °C, max=%.1f °C",
                low_value,
                high_value
            )
            return True

        except BleakError as e:
            _LOGGER.error("BLE error writing floor limits: %s", e)
            self._handle_connection_lost(str(e))
            return False
        
        except Exception as e:
            _LOGGER.error("Failed to write floor limits: %s", e)
            return False

    async def read_room_sensor_calibration(self) -> dict:
        """Read room sensor calibration value."""
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return None
                
            data = await self.client.read_gatt_char(CALIBRATION_VALUE_FOR_ROOM_TEMPERATURE_UUID)
            raw_value = int.from_bytes(data[0:2], byteorder='little', signed=True)
            calibration_value = round(raw_value / 10, 1)
            
            return {
                'calibration_value': calibration_value
            }

        except BleakError as e:
            self._log_ble_error("reading room sensor calibration", e)
            self._handle_connection_lost(str(e), "reading room sensor calibration")
            return None

        except Exception as e:
            self._log_connection_error("Failed to read room sensor calibration: %s", e)
            return None

    async def write_room_sensor_calibration(self, value: float) -> bool:
        """Write room sensor calibration value."""
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return False
                
            if not (-5.0 <= value <= 5.0):
                raise ValueError("Calibration value must be between -5.0 and +5.0 °C")
                
            raw_value = int(value * 10)
            data = raw_value.to_bytes(2, byteorder='little', signed=True)
            
            await self.client.write_gatt_char(
                CALIBRATION_VALUE_FOR_ROOM_TEMPERATURE_UUID,
                data,
                response=True
            )
            
            return True
                
        except BleakError as e:
            _LOGGER.error("BLE error writing room sensor calibration: %s", e)
            self._handle_connection_lost(str(e))
            return False
        
        except Exception as e:
            _LOGGER.error("Failed to write room sensor calibration: %s", e)
            return False

    async def read_software_revision(self) -> Optional[str]:
        """Read software revision string."""
        try:
            if not self.client or not self.client.is_connected:
                return None
            data = await self.client.read_gatt_char(SOFTWARE_REVISION_UUID)
            # Parse format: app;ble;bootloader
            return data.decode('utf-8')

        except BleakError as e:
            _LOGGER.error("BLE error reading software revision: %s", e)
            self._handle_connection_lost(str(e))
            return None
        
        except Exception as e:
            _LOGGER.error("Failed to read software revision: %s", e)
            return None

    async def read_hardware_revision(self) -> Optional[str]:
        """Read hardware revision."""
        try:
            if not self.client or not self.client.is_connected:
                return None
            data = await self.client.read_gatt_char(HARDWARE_REVISION_UUID)
            hw_version = int.from_bytes(data[0:4], byteorder='little')
            return str(hw_version)

        except BleakError as e:
            _LOGGER.error("BLE error reading hardware revision: %s", e)
            self._handle_connection_lost(str(e))
            return None

        except Exception as e:
            _LOGGER.error("Failed to read hardware revision: %s", e)
            return None

    async def read_heating_power(self) -> dict:
        """Read custom heating power configuration from device.
        
        Returns:
            dict with keys:
                heating_power (int): Heating power in Watts (range 0-9999)
        """

        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return None

            # Read raw data from device
            data = await self.client.read_gatt_char(HEATING_POWER_UUID)
            
            heating_power = int.from_bytes(data[0:2], byteorder='little')

            return {
                'heating_power': heating_power
            }

        except BleakError as e:
            self._log_ble_error("reading custom heating power value", e)
            self._handle_connection_lost(str(e), "reading custom heating power value")
            return None

        except Exception as e:
            self._log_connection_error("Failed to read custom heating power value: %s", e)
            return None

    async def write_heating_power(self, value: int) -> bool:
        """Write custom heating power configuration to device.
        
        Args:
            value (int): Heating power in Watts (range 0-9999)
            
        Returns:
            bool: True if successful, False otherwise
        """

        if not (0 <= value <= 9999):
            _LOGGER.error("Heating power value must be between 0 and 9999")
            return False

        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return False
                
            data = value.to_bytes(2, byteorder='little')
            
            await self.client.write_gatt_char(HEATING_POWER_UUID, data, response=True)

            return True

        except BleakError as e:
            _LOGGER.error("BLE error writing custom heating power value: %s", e)
            self._handle_connection_lost(str(e))
            return False

        except Exception as e:
            _LOGGER.error("Failed to write custom heating power value: %s", e)
            return False

    async def read_floor_area(self) -> dict:
        """Read custom floor area configuration from device.
        
        Returns:
            dict with keys:
                floor_area (int): Floor area in square meters (m²)
        """
            
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return None

            # Read raw data from device
            data = await self.client.read_gatt_char(FLOOR_AREA_UUID)
            
            floor_area = int.from_bytes(data[0:2], byteorder='little')

            return {
                'floor_area': floor_area
            }

        except BleakError as e:
            _LOGGER.error("BLE error reading custom floor area value: %s", e)
            self._handle_connection_lost(str(e))
            return None

        except Exception as e:
            _LOGGER.error("Failed to read custom floor area value: %s", e)
            return None

    async def write_floor_area(self, value: int) -> bool:
        """Write custom floor area configuration to device.
        
        Args:
            value (int): Floor area in square meters (m²)
            
        Returns:
            bool: True if successful, False otherwise
            
        Note:
            Maximum value is 65535 due to uint16_t limitation
        """

        if not (0 <= value <= 65535):
            _LOGGER.error("Floor area value must be between 0 and 65535 for uint16_t")
            return False

        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return False
                
            data = value.to_bytes(2, byteorder='little')
            
            await self.client.write_gatt_char(FLOOR_AREA_UUID, data, response=True)

            return True

        except BleakError as e:
            _LOGGER.error("BLE error writing custom floor area value: %s", e)
            self._handle_connection_lost(str(e))
            return False
        
        except Exception as e:
            _LOGGER.error("Failed to write custom floor area value: %s", e)
            return False

    async def read_energy_unit(self) -> dict:
        """Read energy unit configuration from device.
        
        Returns:
            dict with keys:
                currency_code (int): Currency code number
                currency_name (str): Currency name (e.g. "EUR")
                currency_symbol (str): Currency symbol (e.g. "€") 
                price (float): Price per kWh
                
        Example return value:
            {
                'currency_code': 1,
                'currency_name': 'EUR',
                'currency_symbol': '€',
                'price': 12.34
            }
        """

        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return None

            # Read raw data from device
            data = await self.client.read_gatt_char(ENERGY_UNIT_UUID)
            
            # Parse currency (first byte)
            currency = data[0]
            
            # Parse price (bytes 2-3 as unsigned int16, scaled by 100)
            price_raw = int.from_bytes(data[2:4], byteorder='little')
            price = price_raw / 100.0

            return {
                'currency_code': currency,
                'currency_name': CURRENCY_MAP.get(currency, "Unknown"),
                'currency_symbol': CURRENCY_SYMBOLS.get(currency, ""),
                'price': price
            }
        
        except BleakError as e:
            self._log_ble_error("reading energy unit configuration", e)
            self._handle_connection_lost(str(e), "reading energy unit configuration")
            return None

        except Exception as e:
            self._log_connection_error("Failed to read energy unit configuration: %s", e)
            return None

    async def write_energy_unit(self, currency: int, price: float) -> bool:
        """Write energy unit configuration to device."""

        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return False
            
            if not (0 <= price <= 655.35):
                _LOGGER.error("Price must be between 0 and 655.35: %s", price)
                return False

            # Prepare data packet
            data = bytearray(4)
            data[0] = currency  # Currency code
            data[1] = 0  # Unused byte

            # Convert price to integer scaled by 100
            price_raw = int(price * 100)
            data[2:4] = price_raw.to_bytes(2, byteorder='little')

            # Write to device
            await self.client.write_gatt_char(ENERGY_UNIT_UUID, data, response=True)
            
            _LOGGER.debug(
                "Wrote energy unit config for %s (%s) - Currency: %s (%d), Price: %.2f",
                self.device_name, self.mac_address,
                CURRENCY_MAP.get(currency, "Unknown"), currency, price
            )
            return True

        except BleakError as e:
            _LOGGER.error("BLE error writing energy unit configuration: %s", e)
            self._handle_connection_lost(str(e))
            return False

        except Exception as e:
            _LOGGER.error("Failed to write energy unit configuration: %s", e)
            return False

    async def read_power_consumption(self) -> dict:
        """Read real time power consumption data.
        
        Returns:
            dict: Dictionary containing:
                - 'timestamp': datetime object of the header timestamp
                - 'measurements': List of dicts with:
                    - 'timestamp': datetime of the measurement
                    - 'ratio': Power consumption ratio (0-100%)
        """
        try:
            data = await self.read_split_characteristic(REAL_TIME_INDICATION_POWER_CONSUMPTION_UUID)
            
            if not data:
                _LOGGER.debug("No data received from device")
                return None
            
            if len(data) < 4:
                _LOGGER.error("Data too short, expected at least 4 bytes for header")
                return None

            # Parse header timestamp
            hour = data[0]  # uint8 hour
            day = data[1]   # uint8 day
            month = data[2] # uint8 month
            year = data[3]  # uint8 year (0-255)

            measurements = []
            timestamp = None

            # Process measurement pairs (delta hour and ratio)
            for i in range(24):  # 25 hours of data
                offset = 4 + i * 2  # Start after header, 2 bytes per measurement
                delta_hours = data[offset]
                ratio = data[offset + 1]

                # Skip invalid values (0xff)
                if ratio == 0xff:
                    continue

                # Calculate timestamp for this measurement
                timestamp = datetime(2000 + year, month, day, hour, tzinfo=dt_util.UTC) - timedelta(hours=delta_hours)

                measurements.append({
                    'timestamp': timestamp,
                    'ratio': ratio
                })

            if not measurements:
                return None

            return {
                'timestamp': timestamp,
                'measurements': measurements
            }

        except BleakError as e:
            _LOGGER.error("BLE error reading power consumption: %s", e)
            self._handle_connection_lost(str(e))
            return None

        except Exception as e:
            _LOGGER.error("Error reading power consumption: %s", e)
            return None

    async def read_monitoring_data(self) -> Optional[dict]:
        """Read monitoring data from device which contains power and temperature history.
        
        Returns:
            dict containing:
                - daily_power: List of last 7 days power consumption data
                - monthly_power: List of last 12 months power consumption data
                - temperature_history: List of hourly temperature readings for past week
            None if read fails
        """
        try:
            data = await self.read_split_characteristic(MONITORING_DATA_UUID)
            if not data:
                _LOGGER.debug("No monitoring data received from device")
                return None
            
            result = {
                'daily_power': [],
                'monthly_power': [],
                'temperature_history': []
            }

            # Current position in data array
            pos = 0

            # Parse daily power data (7 days)
            # Daily data starts from beginning of the data buffer (pos = 0)
            # Header: day(1) + month(1) + year(1) = 3 bytes
            # Data per day: delta_day(1) + ratio(1) = 2 bytes
            if len(data) >= pos + 3:
                day = data[pos]
                month = data[pos + 1]
                year = data[pos + 2]
                pos += 3

                # Process 7 days of power data
                for _ in range(7):
                    if len(data) >= pos + 2:
                        delta_days = data[pos]
                        ratio_raw = data[pos + 1]
                        
                        timestamp = datetime(2000 + year, month, day, tzinfo=dt_util.UTC) - timedelta(days=delta_days)
                        
                        # Convert raw value to ratio, using None for unset values (0xff)
                        ratio = None if ratio_raw == 0xff else ratio_raw

                        # Store the values in result
                        result['daily_power'].append({
                            'time': timestamp.isoformat(),
                            'ratio': ratio
                        })
                        pos += 2

            # Parse last 12 month power data
            # Offset calculation: daily data uses 19 bytes, so monthly starts at 19
            if len(data) >= 19:  # Need at least daily data section length before monthly
               pos = 19  # Skip daily data section (3 bytes header + 7 * 2 bytes data = 19)
               
               # Header: month(1) + year(1) = 2 bytes
               # Data per month: delta_month(1) + ratio(1) = 2 bytes
               if len(data) >= pos + 2:
                   month = data[pos]
                   year = data[pos + 1]
                   pos += 2

                   # Process 12 months of power data
                   for _ in range(12):
                       if len(data) >= pos + 2:
                           delta_months = data[pos]
                           ratio_raw = data[pos + 1]

                           # Calculate timestamp using relativedelta for accurate month subtraction
                           timestamp = datetime(2000 + year, month, 1, tzinfo=dt_util.UTC) - relativedelta(months=delta_months)
                           
                           # Convert raw value to ratio, using None for unset values (0xff)
                           ratio = None if ratio_raw == 0xff else ratio_raw

                           # Store the values in result
                           result['monthly_power'].append({
                               'time': timestamp.isoformat(),
                               'ratio': ratio
                           })
                           pos += 2

            # Parse temperature history (24 hours * 7 days)
            if len(data) >= 47:  # 19 (daily) + 28 (monthly) bytes minimum before temperature data
               pos = 47  # Skip daily (19) and monthly (28) data sections
               
               # Header: hour(1) + day(1) + month(1) + year(1) = 4 bytes
               if len(data) >= pos + 4:
                   hour = data[pos]
                   day = data[pos + 1]
                   month = data[pos + 2]
                   year = data[pos + 3]
                   pos += 4

                   # Process 168 hours (24*7) of temperature data
                   # Data per hour: delta_hour(1) + floor_temp(2) + room_temp(2) = 5 bytes
                   for _ in range(168):
                       if len(data) >= pos + 5:
                           delta_hours = data[pos]
                           
                           # Get raw temperature values from bytes
                           floor_temp_raw = int.from_bytes(data[pos+1:pos+3], byteorder='little', signed=True)
                           room_temp_raw = int.from_bytes(data[pos+3:pos+5], byteorder='little', signed=True)

                           # Calculate timestamp for this measurement
                           timestamp = datetime(2000 + year, month, min(max(1, day), 28), hour, tzinfo=dt_util.UTC) - timedelta(hours=delta_hours)

                           # Convert raw values to temperatures, using None for unset values (0x7fff)
                           floor_temp = None if floor_temp_raw == 0x7fff else floor_temp_raw / 10
                           room_temp = None if room_temp_raw == 0x7fff else room_temp_raw / 10
                           
                           # Store the values in result
                           result['temperature_history'].append({
                               'time': timestamp.isoformat(),
                               'floor_temp': floor_temp,
                               'room_temp': room_temp,
                           })
                           pos += 5

            return result

        except BleakError as e:
            self._log_ble_error("reading monitoring data", e)
            self._handle_connection_lost(str(e), "reading monitoring data")
            return None
        
        except Exception as e:
            _LOGGER.error("Error reading monitoring data: %s", e)
            return None

    async def read_vacation_time(self, force: bool = False) -> Optional[dict]:
        """Read vacation time configuration from device.

        Args:
            force: If True, attempt read even if device previously reported unsupported.
                   Use this when user explicitly enables vacation mode.
        """
        # Skip if we already know this device doesn't support vacation
        if self._vacation_supported is False and not force:
            _LOGGER.debug(
                "[%s] Skipping vacation read - characteristic not supported on this device",
                self._get_device_identifier()
            )
            return None

        try:
            if not self.client or not self.client.is_connected:
                return None
            data = await self.client.read_gatt_char(VACATION_TIME_UUID)

            if not data or len(data) < 15:
                _LOGGER.error("Invalid vacation time data length")
                return None

            # Parse wall clock time from device
            from_year = 2000 + data[0]
            from_month = data[1]
            from_day = data[2]
            from_hour = data[3]
            from_minute = data[4]

            # Create wall clock time as naive datetime
            time_from_naive = datetime(from_year, from_month, from_day, from_hour, from_minute)
            # Assume it's local time and convert to UTC for Home Assistant
            time_from = dt_util.as_utc(dt_util.as_local(time_from_naive))

            # Parse time to wall clock time
            to_year = 2000 + data[5]
            to_month = data[6]
            to_day = data[7]
            to_hour = data[8]
            to_minute = data[9]

            # Create wall clock time as naive datetime
            time_to_naive = datetime(to_year, to_month, to_day, to_hour, to_minute)
            # Assume it's local time and convert to UTC for Home Assistant
            time_to = dt_util.as_utc(dt_util.as_local(time_to_naive))

            # Parse temperature offset
            offset_temp_raw = int.from_bytes(data[10:12], byteorder='little', signed=True)
            offset_temperature = offset_temp_raw / 100

            # Parse remaining fields
            # Convert percentage offset byte to signed int (range -128 to 127)
            offset_percentage = int.from_bytes([data[12]], byteorder='little', signed=True)
            enabled = bool(data[13])
            active = bool(data[14])

            # Successfully read - mark as supported
            self._vacation_supported = True

            return {
                'time_from': time_from,
                'time_to': time_to,
                'offset_temperature': offset_temperature,
                'offset_percentage': offset_percentage,
                'enabled': enabled,
                'active': active,
                'raw_data': data.hex()  # Include raw data for logging
            }

        except BleakError as e:
            error_str = str(e)
            # "Characteristic not found" is NOT a connection loss - it means
            # the service cache is stale or this device doesn't support vacation.
            # Don't trigger disconnect tracking for this.
            if "not found" in error_str.lower():
                # Mark as unsupported to skip future reads
                self._vacation_supported = False
                _LOGGER.debug(
                    "[%s] Vacation characteristic not supported - disabling future reads",
                    self._get_device_identifier()
                )
                return None
            # Other BleakErrors indicate actual connection issues
            self._log_ble_error("reading vacation time", e)
            self._handle_connection_lost(str(e), "reading vacation time")
            return None

        except Exception as e:
            self._log_connection_error("Error reading vacation time: %s", e)
            return None

    async def write_vacation_time(
       self,
       time_from: datetime,
       time_to: datetime,
       offset_temperature: float,
       offset_percentage: int,
       enabled: bool
    ) -> bool:
       """Write vacation time configuration to device.
       
       Args:
           time_from (datetime): Start time of vacation (UTC)
           time_to (datetime): End time of vacation (UTC)
           offset_temperature (float): Temperature offset in degrees (-20 to +20)
           offset_percentage (int): Percentage offset (-100% to 100%)
           enabled (bool): Enable/disable vacation mode
       """
       try:
           if not self.client or not self.client.is_connected:
               return False
           # Read current settings to preserve active state
           current_settings = await self.read_vacation_time()
           current_active = False
           if current_settings and 'active' in current_settings:
               current_active = current_settings['active']
               
           # Validate input ranges
           if not (-20 <= offset_temperature <= 20):
               raise ValueError("Temperature offset must be between -20 and +20")
               
           if not (-100 <= offset_percentage <= 100):
               raise ValueError("Percentage offset must be between -100 and 100")

           # Convert UTC times to local (wall clock) times
           local_from = dt_util.as_local(time_from)
           local_to = dt_util.as_local(time_to)
           
           # Format for device (remove timezone info)
           from_year = local_from.year - 2000
           if not (0 <= from_year <= 255):
               raise ValueError(f"Start year must be between 2000-2255, got {local_from.year}")
               
           to_year = local_to.year - 2000
           if not (0 <= to_year <= 255):
               raise ValueError(f"End year must be between 2000-2255, got {local_to.year}")

           # Create data packet
           data = bytearray(15)
           
           # Time from (local wall clock)
           data[0] = from_year
           data[1] = local_from.month
           data[2] = local_from.day
           data[3] = local_from.hour
           data[4] = local_from.minute
           
           # Time to (local wall clock)
           data[5] = to_year
           data[6] = local_to.month
           data[7] = local_to.day
           data[8] = local_to.hour
           data[9] = local_to.minute

           # Temperature offset
           temp_raw = int(offset_temperature * 100)
           data[10:12] = temp_raw.to_bytes(2, byteorder='little', signed=True)
           
           # Percentage and enabled
           # Convert percentage offset to signed int8
           data[12] = offset_percentage.to_bytes(1, byteorder='little', signed=True)[0]
           data[13] = 1 if enabled else 0  # User-set enabled state - byte 13
           data[14] = 1 if current_active else 0  # Preserve current active state - byte 14 (read only)
           
           await self.client.write_gatt_char(VACATION_TIME_UUID, data)
           return True

       except BleakError as e:
           _LOGGER.error("BLE error writing vacation time: %s", e)
           self._handle_connection_lost(str(e))
           return False

       except Exception as e:
           _LOGGER.error("Error writing vacation time: %s", e)
           return False

    async def read_calendar_mode(self) -> Optional[dict]:
        """Read calendar mode setting from device.
        
        Returns:
            dict with key 'enabled' (bool) or None if failed
        """
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return None

            # Read single byte from device
            data = await self.client.read_gatt_char(CALENDAR_MODE_UUID)
            enabled = bool(data[0])

            return {'enabled': enabled}

        except BleakError as e:
            self._log_ble_error("reading calendar mode", e)
            self._handle_connection_lost(str(e), "reading calendar mode")
            return None
        except Exception as e:
            self._log_connection_error("Failed to read calendar mode: %s", e)
            return None

    async def write_calendar_mode(self, enabled: bool) -> bool:
        """Write calendar mode setting to device.
        
        Args:
            enabled: True to enable calendar mode, False to disable
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return False

            # Create single byte data
            data = bytes([1 if enabled else 0])
            
            # Write to device
            await self.client.write_gatt_char(CALENDAR_MODE_UUID, data, response=True)
            
            _LOGGER.debug("Action [Calendar Mode %s] for [%s]: success",
                         "Enable" if enabled else "Disable", self.mac_address)
            return True

        except BleakError as e:
            _LOGGER.error("BLE error writing calendar mode: %s", e)
            self._handle_connection_lost(str(e))
            return False
        except Exception as e:
            _LOGGER.error("Failed to write calendar mode: %s", e)
            return False

    async def read_calendar_day(self, day: int) -> Optional[dict]:
        """Read calendar day programs from device.
        
        Args:
            day: Day number (1=Monday, 7=Sunday)
            
        Returns:
            dict with 'day' and 'programs' list, or None if failed
        """
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return None
                
            if not (1 <= day <= 7):
                _LOGGER.error("Invalid day number: %s (must be 1-7)", day)
                return None

            # Write day number to control characteristic
            await self.client.write_gatt_char(CALENDAR_CONTROL_UUID, bytes([day]), response=True)
            
            # Add small delay to let device process the request
            await asyncio.sleep(0.2)
            
            # Read split data from calendar day characteristic
            data = await self.read_split_characteristic(CALENDAR_DAY_UUID)
            
            if not data:
                _LOGGER.error("No calendar day data received")
                return None

            # Parse day number
            day_number = data[0]

            # Calculate number of programs from data length
            if len(data) == 1:
                # Empty day
                programs = []
            elif (len(data) - 1) % 8 == 0:
                # Valid program data: (length - 1) must be divisible by 8
                program_count = (len(data) - 1) // 8
                programs = []
                
                # Parse each program
                for i in range(program_count):
                    offset = 1 + i * 8  # Start after day byte, 8 bytes per program
                    
                    start_hour = data[offset]
                    start_minute = data[offset + 1]
                    end_hour = data[offset + 2]
                    end_minute = data[offset + 3]
                    temp_offset_raw = int.from_bytes(data[offset + 4:offset + 6], byteorder='little', signed=True)
                    temp_offset = temp_offset_raw / 100.0  # Convert from device format (200 = 2.0°C)
                    power_offset = int.from_bytes([data[offset + 6]], byteorder='little', signed=True)
                    enabled = bool(data[offset + 7])
                    
                    program = {
                        'start_hour': start_hour,
                        'start_minute': start_minute,
                        'end_hour': end_hour,
                        'end_minute': end_minute,
                        'temp_offset': temp_offset,
                        'power_offset': power_offset,
                        'enabled': enabled
                    }
                    programs.append(program)

            else:
                _LOGGER.error("Invalid calendar day data length: %d (not 1 + multiple of 8)", len(data))
                return None

            return {
                'day': day_number,
                'programs': programs
            }

        except BleakError as e:
            _LOGGER.error("BLE error reading calendar day: %s", e)
            self._handle_connection_lost(str(e))
            return None
        except Exception as e:
            _LOGGER.error("Failed to read calendar day: %s", e)
            return None

    async def write_calendar_day(self, day: int, programs: list) -> bool:
        """Write calendar day programs to device.
        
        Args:
            day: Day number (1=Monday, 7=Sunday)
            programs: List of up to 6 program dicts with keys:
                     start_hour, start_minute, end_hour, end_minute,
                     temp_offset, power_offset, enabled
                     
        Returns:
            True if successful, False otherwise
        """
        try:
            if not self.client or not self.client.is_connected:
                self._log_connection_error("Device not connected.")
                return False
                
            if not (1 <= day <= 7):
                _LOGGER.error("Invalid day number: %s (must be 1-7)", day)
                return False
                
            if len(programs) > 6:
                _LOGGER.error("Too many programs: %s (max 6)", len(programs))
                return False

            # Create 49-byte data packet
            data = bytearray(49)
            data[0] = day
            
            # Fill programs (pad with zeroes if less than 6)
            for i in range(6):
                offset = 1 + i * 8
                
                if i < len(programs):
                    program = programs[i]
                    
                    # Validate program data
                    for field in ['start_hour', 'start_minute', 'end_hour', 'end_minute', 'temp_offset', 'power_offset', 'enabled']:
                        if field not in program:
                            _LOGGER.error("Missing field '%s' in program %d", field, i)
                            return False
                    
                    data[offset] = program['start_hour']
                    data[offset + 1] = program['start_minute']
                    data[offset + 2] = program['end_hour']
                    data[offset + 3] = program['end_minute']
                    
                    # Convert temperature offset to device format (20.5°C = 2050)
                    temp_raw = int(program['temp_offset'] * 100)
                    data[offset + 4:offset + 6] = temp_raw.to_bytes(2, byteorder='little', signed=True)
                    
                    # Power offset as signed int8
                    data[offset + 6] = program['power_offset'].to_bytes(1, byteorder='little', signed=True)[0]
                    data[offset + 7] = 1 if program['enabled'] else 0
                else:
                    # Empty program - all zeros (disabled)
                    for j in range(8):
                        data[offset + j] = 0

            # Tell device which day we're writing to
            await self.client.write_gatt_char(CALENDAR_CONTROL_UUID, bytes([day]), response=True)

            # Write using split protocol
            await self.write_split_characteristic(CALENDAR_DAY_UUID, bytes(data))

            # Add small delay to let device process the request
            await asyncio.sleep(0.2)
            
            # Save to flash (write 0 to control characteristic)
            await self.client.write_gatt_char(CALENDAR_CONTROL_UUID, bytes([0]), response=True)

            return True

        except BleakError as e:
            _LOGGER.error("BLE error writing calendar day: %s", e)
            self._handle_connection_lost(str(e))
            return False
        except Exception as e:
            _LOGGER.error("Failed to write calendar day: %s", e)
            return False

    async def read_force_control(self) -> Optional[dict]:
        """Read force control / external control configuration from device.

        Returns:
            dict with keys:
                enabled (bool): External control enabled/disabled
                mode (int): External control mode number
                mode_name (str): Human-readable mode name
                temperature (float): Absolute temperature for mode 5 (5-35°C)
                temperature_offset (float): Temperature offset for mode 6 (-20 to +20°C)
                data_length (int): Length of data received from device
            None if read fails

        Note:
            Mode values:
            - 1 = OFF (disabled)
            - 5 = Temperature (absolute target, uses byte[8-9])
            - 6 = Temperature change (offset from normal, uses byte[12-13])
        """
        try:
            await self.ensure_connection()

            if not self.client or not self.client.is_connected:
                _LOGGER.error("Device not connected.")
                return None

            data = await self.client.read_gatt_char(FORCE_CONTROL_UUID)
            device_name = self.device_name or "Unknown Device"

            if len(data) >= 19:
                # Extended 19-byte format
                mode = data[17]

                # Mode 5 "Temperature": absolute temperature in byte[8-9]
                temp_raw = int.from_bytes(data[8:10], byteorder='little')
                temperature = temp_raw / 10.0

                # Mode 6 "Temperature change": offset in byte[12-13] (signed)
                offset_raw = int.from_bytes(data[12:14], byteorder='little', signed=True)
                temperature_offset = offset_raw / 10.0

                mode_names = EXTERNAL_CONTROL_MODES

                _LOGGER.debug(
                    "Read Force Control %s for %s: mode=%s, temp=%.1f°C, offset=%+.1f°C",
                    device_name, self.mac_address,
                    mode_names.get(mode, "Unknown"),
                    temperature, temperature_offset
                )

                return {
                    'enabled': mode in (5, 6),
                    'mode': mode,
                    'mode_name': EXTERNAL_CONTROL_MODES.get(mode, "Unknown"),
                    'temperature': temperature,
                    'temperature_offset': temperature_offset,
                    'data_length': len(data)
                }

            elif len(data) == 1:
                # Original 1-byte format (potentiometer value only 0-100%)
                _LOGGER.debug(
                    "Read Force Control %s for %s: legacy 1-byte format, value=%d%%",
                    device_name, self.mac_address, data[0]
                )

                return {
                    'enabled': False,
                    'mode': 1,
                    'mode_name': "Off",
                    'temperature': 20.0,
                    'temperature_offset': 0.0,
                    'data_length': len(data)
                }

            _LOGGER.error(
                "Read Force Control %s for %s: unexpected data length %d",
                device_name, self.mac_address, len(data)
            )
            return None

        except BleakError as e:
            _LOGGER.error("BLE error reading force control: %s", e)
            self._handle_connection_lost(str(e))
            return None

        except Exception as e:
            _LOGGER.error("Failed to read force control: %s", e)
            return None

    async def write_force_control(self, mode: int, temperature: float, temperature_offset: float) -> bool:
        """Write force control / external control configuration to device.

        Args:
            enabled: Enable/disable external control
            mode: External control mode (5=Temperature, 6=Temperature change)
            temperature: Absolute temperature for mode 5 (5.0 to 50.0°C)
            temperature_offset: Temperature offset for mode 6 (-20.0 to +20.0°C)

        Returns:
            True if successful, False otherwise
        """
        try:
            await self.ensure_connection()

            if not self.client or not self.client.is_connected:
                _LOGGER.error("Device not connected.")
                return False

            device_name = self.device_name or "Unknown Device"

            # Read current values to preserve unchanged settings
            current = await self.client.read_gatt_char(FORCE_CONTROL_UUID)
            if not current:
                _LOGGER.error(
                    "Write Force Control %s for %s: could not read current settings",
                    device_name, self.mac_address
                )
                return False

            # Check for legacy 1-byte format (old firmware)
            if len(current) < 19:
                _LOGGER.debug(
                    "Write Force Control %s for %s: device uses legacy 1-byte format, external control not supported",
                    device_name, self.mac_address
                )
                return False

            # Start with current data
            data = bytearray(current)

            # Update mode 5 temperature (byte[8-9])
            temp_value = int(max(5.0, min(35.0, temperature)) * 10)
            data[8:10] = temp_value.to_bytes(2, byteorder='little')

            # Update mode 6 offset (byte[12-13], signed)
            offset_value = int(max(-20.0, min(20.0, temperature_offset)) * 10)
            data[12:14] = offset_value.to_bytes(2, byteorder='little', signed=True)

            # Set mode
            if mode in EXTERNAL_CONTROL_MODES:
                data[17] = mode

            await self.client.write_gatt_char(FORCE_CONTROL_UUID, data, response=True)

            mode_names = {2: "Off", 5: "Temperature", 6: "Temperature change"}

            _LOGGER.debug(
                "Wrote Force Control %s for %s: mode=%s, temp=%.1f°C, offset=%+.1f°C",
                device_name, self.mac_address,
                mode_names.get(data[17], "Unknown"),
                temperature, temperature_offset
            )

            return True

        except BleakError as e:
            _LOGGER.error("BLE error writing force control: %s", e)
            self._handle_connection_lost(str(e))
            return False

        except Exception as e:
            _LOGGER.error("Failed to write force control: %s", e)
            return False
