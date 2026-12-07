"""The EZFacility Lap Lanes integration.

Unofficial. Polls the public JSON endpoint behind your facility's EZFacility
Sessions page. No login is involved; booking happens in your own browser.
"""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import EzFacilityCoordinator

PLATFORMS = [Platform.SENSOR]

type EzFacilityConfigEntry = ConfigEntry[EzFacilityCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: EzFacilityConfigEntry) -> bool:
    coordinator = EzFacilityCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: EzFacilityConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: EzFacilityConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
