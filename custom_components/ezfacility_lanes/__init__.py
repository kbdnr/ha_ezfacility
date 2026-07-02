"""The EZFacility Lap Lanes integration.

Unofficial. Polls the internal JSON endpoints your gym's EZFacility
self-service portal already uses, reusing a session cookie you captured
after logging in yourself (see tools/capture_session.py in this repo).
Does not touch login or reCAPTCHA.
"""
from __future__ import annotations

import datetime as dt

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DEFAULT_SCAN_INTERVAL_MINUTES, DOMAIN
from .coordinator import EzFacilityCoordinator

PLATFORMS = ["sensor", "binary_sensor"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.setdefault(DOMAIN, {})

    scan_minutes = entry.options.get(
        "scan_interval_minutes", DEFAULT_SCAN_INTERVAL_MINUTES
    )
    coordinator = EzFacilityCoordinator(
        hass, entry, update_interval=dt.timedelta(minutes=scan_minutes)
    )
    await coordinator.async_config_entry_first_refresh()

    hass.data[DOMAIN][entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok
