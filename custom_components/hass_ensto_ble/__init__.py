"""The Ensto BLE integration."""
from __future__ import annotations

import logging
import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers import entity_registry as er
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    SIGNAL_DATETIME_UPDATE,
    CURRENCY_MAP,
)

from .config_flow import CONF_CURRENCY, DEFAULT_CURRENCY
from .ensto_thermostat_manager import EnstoThermostatManager, _BLEDiagLogger

# Use custom logger that redirects errors/warnings to diagnostic file
_LOGGER = _BLEDiagLogger(__name__)

# List of supported platforms for this integration
PLATFORMS = [Platform.SENSOR, Platform.SWITCH, Platform.SELECT, Platform.NUMBER, Platform.DATETIME]

# Set services
SERVICE_SET_TIME = "set_device_time"
SERVICE_GET_CALENDAR_DAY = "get_calendar_day"
SERVICE_SET_CALENDAR_DAY = "set_calendar_day"
SERVICE_DIAGNOSE_BLE = "diagnose_ble"
SERVICE_FORCE_RECONNECT = "force_reconnect"
SERVICE_UNPAIR_DEVICE = "unpair_device"

GET_DAY_SCHEMA = vol.Schema({
    vol.Required("day"): vol.Range(min=1, max=7)
})

SET_DAY_SCHEMA = vol.Schema({
    vol.Required("day"): vol.Range(min=1, max=7),
    vol.Required("programs"): vol.All(vol.Length(max=6), [
        vol.Schema({
            vol.Required("start_hour"): vol.Range(min=0, max=23),
            vol.Required("start_minute"): vol.Range(min=0, max=59),
            vol.Required("end_hour"): vol.Range(min=0, max=23),
            vol.Required("end_minute"): vol.Range(min=0, max=59),
            vol.Required("temp_offset"): vol.Range(min=-20, max=20),
            vol.Required("power_offset"): vol.Range(min=-100, max=100),
            vol.Required("enabled"): bool
        })
    ])
})

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Ensto BLE from a config entry."""
    try:
        # Initialize the thermostat manager
        manager = EnstoThermostatManager(hass, entry.data["mac_address"])
        
        # Setup scanner and verify connection
        manager.setup()
        await manager.ensure_connection()
        
        # Store the manager instance
        hass.data.setdefault(DOMAIN, {})
        hass.data[DOMAIN][entry.entry_id] = manager

        # Read device information
        manager.sw_version = await manager.read_software_revision()
        manager.hw_version = await manager.read_hardware_revision()

        # Update config entry title with current info
        title = f"{manager.model_number or 'Unknown Model'} {manager.device_name or entry.data['mac_address']}"
        hass.config_entries.async_update_entry(entry, title=title)

        # Initialize device currency from config flow
        try:
            config_currency = entry.data.get(CONF_CURRENCY, DEFAULT_CURRENCY)
            success = await manager.write_energy_unit(config_currency, 0.0)
            
            if not success:
                _LOGGER.warning("Failed to set device currency")
                
        except Exception as e:
            _LOGGER.warning("Failed to initialize device currency: %s", e)

        async def set_device_time(call: ServiceCall) -> None:
            """Set device time to match Home Assistant time."""

            # Get current UTC time from Home Assistant
            utc_now = dt_util.utcnow()
            
            # Extract the target entity from service call data
            target_entity = call.data.get("entity_id")
                
            if not target_entity:
                _LOGGER.error("No target entity specified")
                return

            # Handle both single entity and multiple entities if given by user
            if isinstance(target_entity, list):
                entity_ids = target_entity
            else:
                entity_ids = [target_entity]

            # Debug timezone info once (applies to all devices)
            _LOGGER.debug("Action [Set Device Time]: setting UTC time %s", utc_now.strftime('%Y-%m-%d %H:%M:%S'))

            # Process each entity
            for entity_id in entity_ids:
                # Get the entity registry entry for the target
                entity_registry = er.async_get(hass)
                entity_entry = entity_registry.async_get(entity_id)
                
                # Get config entry id from entity entry
                config_entry_id = entity_entry.config_entry_id
                
                # Get the correct thermostat manager instance for this device
                manager = hass.data[DOMAIN][config_entry_id]
                
                # Read current DST settings from the device
                current_dst_settings = await manager.read_daylight_saving()
                dst_enabled = current_dst_settings.get('enabled', False) if current_dst_settings else False

                # Calculate timezone offset based on DST setting (same logic as DST switch)
                ha_tz = dt_util.DEFAULT_TIME_ZONE
                
                if dst_enabled:
                    # DST enabled: use base timezone offset (standard time)
                    january_utc = utc_now.replace(month=1, day=15)
                    january_local = january_utc.astimezone(ha_tz)
                    tz_offset = int(january_local.utcoffset().total_seconds() / 60)

                    _LOGGER.debug("Action [Set Device Time] for [%s]: DST enabled, using base offset %d min", 
                                manager.mac_address, tz_offset)
                else:
                    # DST disabled: use current offset (includes DST if active)
                    local_now = utc_now.astimezone(ha_tz)
                    tz_offset = int(local_now.utcoffset().total_seconds() / 60)
                    _LOGGER.debug("Action [Set Device Time] for [%s]: DST disabled, using current offset %d min", 
                                manager.mac_address, tz_offset)

                # Write UTC time to the device
                if await manager.write_date_and_time(
                    utc_now.year,
                    utc_now.month,
                    utc_now.day,
                    utc_now.hour,
                    utc_now.minute,
                    utc_now.second
                ):
                    # Update timezone and DST settings while preserving DST state
                    await manager.write_daylight_saving(
                        enabled=dst_enabled,
                        winter_to_summer=60,
                        summer_to_winter=60,
                        timezone_offset=tz_offset
                    )
                    
                    _LOGGER.debug("Action [Set Device Time] for [%s]: successfully set time with DST=%s, offset=%d min", 
                                manager.mac_address, dst_enabled, tz_offset)
                                        
                    # Notify only datetime sensor to update
                    async_dispatcher_send(hass, SIGNAL_DATETIME_UPDATE.format(manager.mac_address))
                else:
                    _LOGGER.error("Action [Set Device Time] for [%s]: failed to set time", manager.mac_address)

        async def get_calendar_day(call: ServiceCall) -> None:
                    """Get calendar day programs service."""
                    # Extract the target entity from service call data
                    target_entity = call.data.get("entity_id")
                        
                    if not target_entity:
                        _LOGGER.error("No target entity specified")
                        return

                    # We only process first entity if multiple are provided
                    if isinstance(target_entity, list):
                        entity_id = target_entity[0]
                    else:
                        entity_id = target_entity

                    # Get the entity registry entry for the target
                    entity_registry = er.async_get(hass)
                    entity_entry = entity_registry.async_get(entity_id)
                    
                    # Get config entry id from entity entry
                    config_entry_id = entity_entry.config_entry_id
                    
                    # Get the correct thermostat manager instance for this device
                    manager = hass.data[DOMAIN][config_entry_id]
                    
                    # Read calendar day
                    day = call.data["day"]
                    result = await manager.read_calendar_day(day)
                    
                    if result:
                        enabled_programs = [p for p in result['programs'] if p['enabled']]
                        programs_str = ", ".join([f"{p['start_hour']:02d}:{p['start_minute']:02d}-{p['end_hour']:02d}:{p['end_minute']:02d} {p['temp_offset']:+.1f}°C" for p in enabled_programs])
                        _LOGGER.debug("Updated %s Calendar Day %d for %s: %d programs loaded [%s]",
                                      manager.device_name or "Unknown Device", day, manager.mac_address,
                                      len(enabled_programs), programs_str)
                    else:
                        _LOGGER.error("Action [Get Calendar Day %d] for [%s]: failed to read", day, manager.mac_address)

        async def set_calendar_day(call: ServiceCall) -> None:
            """Set calendar day programs service."""
            # Extract the target entity from service call data
            target_entity = call.data.get("entity_id")
                
            if not target_entity:
                _LOGGER.error("No target entity specified")
                return

            # We only process first entity if multiple are provided
            if isinstance(target_entity, list):
                entity_id = target_entity[0]
            else:
                entity_id = target_entity

            # Get the entity registry entry for the target
            entity_registry = er.async_get(hass)
            entity_entry = entity_registry.async_get(entity_id)
            
            # Get config entry id from entity entry
            config_entry_id = entity_entry.config_entry_id
            
            # Get the correct thermostat manager instance for this device
            manager = hass.data[DOMAIN][config_entry_id]
            
            # Write calendar day
            day = call.data["day"]
            programs = call.data["programs"]
            success = await manager.write_calendar_day(day, programs)
            
            if success:
                enabled_programs = [p for p in programs if p['enabled']]
                programs_str = ", ".join([f"{p['start_hour']:02d}:{p['start_minute']:02d}-{p['end_hour']:02d}:{p['end_minute']:02d} {p['temp_offset']:+.1f}°C" for p in enabled_programs])
                _LOGGER.debug("Updated %s Calendar Day %d for %s: %d programs saved [%s]",
                              manager.device_name or "Unknown Device", day, manager.mac_address,
                              len(enabled_programs), programs_str)
            else:
                _LOGGER.error("Action [Set Calendar Day %d] for [%s]: failed to write", day, manager.mac_address)

        async def diagnose_ble(call: ServiceCall) -> None:
            """Run BLE environment diagnostics to compare Ensto vs other devices."""
            import os
            from datetime import datetime

            # Get any manager instance (they all have access to the same BLE data)
            manager = None
            all_managers = []
            for entry_id in hass.data[DOMAIN]:
                mgr = hass.data[DOMAIN][entry_id]
                all_managers.append(mgr)
                if manager is None:
                    manager = mgr

            if not manager:
                _LOGGER.error("No Ensto devices configured")
                return

            # Run diagnostics
            result = manager.diagnose_ble_environment()

            # Build summary for log file
            log_path = "/config/logs/ensto_ble_diagnostics.log"
            os.makedirs(os.path.dirname(log_path), exist_ok=True)

            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            log_lines = [
                f"\n{'='*60}",
                f"[{timestamp}] BLE DIAGNOSTIC SUMMARY",
                f"{'='*60}",
            ]

            # Add connection stats from all managers
            log_lines.append("\n--- HEATER CONNECTION STATUS ---")
            for mgr in all_managers:
                stats = mgr.get_disconnect_stats()
                name = mgr.device_name or mgr.mac_address
                log_lines.append(f"{name}:")
                log_lines.append(f"  Connected: {stats['connected']}")
                log_lines.append(f"  Current RSSI: {stats.get('last_rssi')} dBm")
                log_lines.append(f"  Current Proxy: {stats.get('last_proxy')}")
                log_lines.append(f"  Disconnects (1h/24h/total): {stats['disconnects_last_hour']}/{stats['disconnects_last_24h']}/{stats['total_disconnects']}")
                if stats.get('avg_downtime_seconds'):
                    log_lines.append(f"  Avg Downtime: {stats['avg_downtime_seconds']:.1f}s")
                if stats.get('operations_causing_disconnects'):
                    log_lines.append(f"  Problem Operations: {stats['operations_causing_disconnects']}")
                if stats.get('available_proxies'):
                    proxy_str = ", ".join([f"{p['proxy']}:{p['rssi']}dBm{'*' if p['selected'] else ''}" for p in stats['available_proxies']])
                    log_lines.append(f"  Available Proxies: [{proxy_str}]")

            # Add environment comparison
            if 'error' not in result:
                log_lines.append("\n--- BLE ENVIRONMENT COMPARISON ---")
                log_lines.append(f"Active Proxies: {', '.join(result.get('proxies', ['None']))}")

                log_lines.append("\nEnsto Devices:")
                for dev in result.get('ensto_devices', []):
                    log_lines.append(f"  {dev['name']} ({dev['address']}): {dev['rssi']} dBm via {dev['proxy']}")
                if result.get('avg_ensto_rssi'):
                    log_lines.append(f"  Average: {result['avg_ensto_rssi']} dBm")

                log_lines.append("\nOther BLE Devices (top 5):")
                for dev in result.get('other_devices', [])[:5]:
                    log_lines.append(f"  {dev['name']}: {dev['rssi']} dBm via {dev['proxy']}")
                if result.get('avg_other_rssi'):
                    log_lines.append(f"  Average: {result['avg_other_rssi']} dBm")

                if result.get('diagnosis'):
                    log_lines.append("\nDiagnosis:")
                    for diag in result['diagnosis']:
                        log_lines.append(f"  - {diag}")

            log_lines.append(f"\n{'='*60}\n")

            # Write to log file
            with open(log_path, "a") as f:
                f.write("\n".join(log_lines))

            # Create persistent notification with results
            if 'error' in result:
                message = f"**Error:** {result['error']}"
            else:
                message = "## BLE Environment Diagnostic Report\n\n"

                # Proxies
                message += f"**Active Proxies:** {', '.join(result.get('proxies', ['None']))}\n\n"

                # Ensto devices
                message += "### Ensto Thermostats\n"
                for dev in result.get('ensto_devices', []):
                    message += f"- **{dev['name']}** ({dev['address']}): {dev['rssi']} dBm via {dev['proxy']}\n"

                if result.get('avg_ensto_rssi'):
                    message += f"\n**Average Ensto RSSI:** {result['avg_ensto_rssi']} dBm\n"

                # Other BLE devices (top 10 for comparison)
                message += "\n### Other BLE Devices (Top 10 by signal)\n"
                for dev in result.get('other_devices', [])[:10]:
                    message += f"- **{dev['name']}** ({dev['address']}): {dev['rssi']} dBm via {dev['proxy']}\n"

                if result.get('avg_other_rssi'):
                    message += f"\n**Average Other RSSI:** {result['avg_other_rssi']} dBm\n"

                # Diagnosis
                if result.get('diagnosis'):
                    message += "\n### Diagnosis\n"
                    for diag in result['diagnosis']:
                        message += f"- {diag}\n"

                message += f"\n\n*Full log: {log_path}*"

            await hass.services.async_call(
                "persistent_notification",
                "create",
                {
                    "title": "BLE Diagnostic Report",
                    "message": message,
                    "notification_id": "ensto_ble_diagnostic"
                }
            )

            _LOGGER.info("BLE diagnostic report generated - check notifications and %s", log_path)

        async def force_reconnect(call: ServiceCall) -> None:
            """Force reconnection of heaters through best available proxy."""
            # Extract the target entity from service call data
            target_entity = call.data.get("entity_id")

            if not target_entity:
                # If no target, reconnect all heaters
                _LOGGER.info("Force reconnect requested for all heaters")
                for entry_id in hass.data[DOMAIN]:
                    manager = hass.data[DOMAIN][entry_id]
                    try:
                        # Clear cooldown to allow immediate reconnect
                        manager._last_reconnect_attempt = None

                        if manager.client and manager.client.is_connected:
                            await manager.client.disconnect()
                        manager.client = None
                        manager._was_connected = False

                        await manager.connect()
                        _LOGGER.info(
                            "Force reconnect: %s now connected via %s (RSSI: %s)",
                            manager.device_name or manager.mac_address,
                            manager._last_proxy,
                            manager._last_rssi
                        )
                    except Exception as e:
                        _LOGGER.error(
                            "Force reconnect failed for %s: %s",
                            manager.device_name or manager.mac_address, e
                        )
                return

            # Handle specific entity target
            if isinstance(target_entity, list):
                entity_ids = target_entity
            else:
                entity_ids = [target_entity]

            entity_registry = er.async_get(hass)

            for entity_id in entity_ids:
                entity_entry = entity_registry.async_get(entity_id)
                if not entity_entry:
                    continue

                config_entry_id = entity_entry.config_entry_id
                if config_entry_id not in hass.data[DOMAIN]:
                    continue

                manager = hass.data[DOMAIN][config_entry_id]
                try:
                    # Clear cooldown
                    manager._last_reconnect_attempt = None

                    if manager.client and manager.client.is_connected:
                        await manager.client.disconnect()
                    manager.client = None
                    manager._was_connected = False

                    await manager.connect()
                    _LOGGER.info(
                        "Force reconnect: %s now connected via %s (RSSI: %s)",
                        manager.device_name or manager.mac_address,
                        manager._last_proxy,
                        manager._last_rssi
                    )
                except Exception as e:
                    _LOGGER.error(
                        "Force reconnect failed for %s: %s",
                        manager.device_name or manager.mac_address, e
                    )

        async def unpair_device(call: ServiceCall) -> None:
            """Unpair device to clear BLE bonding keys and fix auth failures."""
            target_entity = call.data.get("entity_id")

            if not target_entity:
                # If no target, unpair all heaters
                _LOGGER.info("Unpair requested for all heaters")
                for entry_id in hass.data[DOMAIN]:
                    manager = hass.data[DOMAIN][entry_id]
                    try:
                        success = await manager.unpair_device()
                        if success:
                            _LOGGER.info(
                                "Unpaired %s - bonding keys cleared",
                                manager.device_name or manager.mac_address
                            )
                    except Exception as e:
                        _LOGGER.error(
                            "Unpair failed for %s: %s",
                            manager.device_name or manager.mac_address, e
                        )
                return

            # Handle specific entity target
            if isinstance(target_entity, list):
                entity_ids = target_entity
            else:
                entity_ids = [target_entity]

            entity_registry = er.async_get(hass)

            for entity_id in entity_ids:
                entity_entry = entity_registry.async_get(entity_id)
                if not entity_entry:
                    continue

                config_entry_id = entity_entry.config_entry_id
                if config_entry_id not in hass.data[DOMAIN]:
                    continue

                manager = hass.data[DOMAIN][config_entry_id]
                try:
                    success = await manager.unpair_device()
                    if success:
                        _LOGGER.info(
                            "Unpaired %s - bonding keys cleared",
                            manager.device_name or manager.mac_address
                        )
                except Exception as e:
                    _LOGGER.error(
                        "Unpair failed for %s: %s",
                        manager.device_name or manager.mac_address, e
                    )

        # Only register services if they don't already exist
        if not hass.services.has_service(DOMAIN, SERVICE_SET_TIME):
            hass.services.async_register(
                DOMAIN,
                SERVICE_SET_TIME,
                set_device_time,
            )

        if not hass.services.has_service(DOMAIN, SERVICE_GET_CALENDAR_DAY):
            hass.services.async_register(
                DOMAIN,
                SERVICE_GET_CALENDAR_DAY,
                get_calendar_day,
            )

        if not hass.services.has_service(DOMAIN, SERVICE_SET_CALENDAR_DAY):
            hass.services.async_register(
                DOMAIN,
                SERVICE_SET_CALENDAR_DAY,
                set_calendar_day,
            )

        if not hass.services.has_service(DOMAIN, SERVICE_DIAGNOSE_BLE):
            hass.services.async_register(
                DOMAIN,
                SERVICE_DIAGNOSE_BLE,
                diagnose_ble,
            )

        if not hass.services.has_service(DOMAIN, SERVICE_FORCE_RECONNECT):
            hass.services.async_register(
                DOMAIN,
                SERVICE_FORCE_RECONNECT,
                force_reconnect,
            )

        if not hass.services.has_service(DOMAIN, SERVICE_UNPAIR_DEVICE):
            hass.services.async_register(
                DOMAIN,
                SERVICE_UNPAIR_DEVICE,
                unpair_device,
            )

        # Set up the platforms
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        
        return True
        
    except Exception as ex:
        _LOGGER.error("Error setting up Ensto BLE: %s", str(ex))
        raise ConfigEntryNotReady from ex

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    
    if unload_ok:
        manager = hass.data[DOMAIN].pop(entry.entry_id)
        # Remove the device data from storage file
        # DISABLED: This was causing factory_reset_id to be deleted on every restart/reload
        # Only remove storage data when actually deleting the integration entry
        # await manager.storage_manager.async_remove_device_data(manager.mac_address)
        await manager.cleanup()
    
    # Only remove services if this is the last config entry for the domain
    if not hass.data[DOMAIN]:
        hass.services.async_remove(DOMAIN, SERVICE_SET_TIME)
        hass.services.async_remove(DOMAIN, SERVICE_GET_CALENDAR_DAY)
        hass.services.async_remove(DOMAIN, SERVICE_SET_CALENDAR_DAY)
        hass.services.async_remove(DOMAIN, SERVICE_DIAGNOSE_BLE)
        hass.services.async_remove(DOMAIN, SERVICE_FORCE_RECONNECT)

    return unload_ok
