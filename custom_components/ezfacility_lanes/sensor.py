"""Sensors for EZFacility lap lane openings."""
from __future__ import annotations

import collections
import datetime as dt

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MAX_SLOTS_IN_ATTRIBUTES
from .coordinator import EzFacilityCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities):
    coordinator: EzFacilityCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            EzFacilityOpeningsSensor(coordinator, entry),
            EzFacilityMultiLaneSensor(coordinator, entry),
        ]
    )


def _device_info(entry: ConfigEntry) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name="EZFacility Lap Lanes",
        manufacturer="EZFacility (unofficial)",
        model="Self-Service Portal Poller",
    )


class _BaseLaneSensor(CoordinatorEntity[EzFacilityCoordinator], SensorEntity):
    def __init__(self, coordinator: EzFacilityCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_device_info = _device_info(entry)


class EzFacilityOpeningsSensor(_BaseLaneSensor):
    """Total number of bookable lap-lane slots in the lookahead window."""

    _attr_name = "Lap Lane Openings"
    _attr_icon = "mdi:pool"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_lane_openings"

    @property
    def native_value(self):
        if not self.coordinator.data:
            return None
        return len(self.coordinator.data.bookable_slots)

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        if not data:
            return {}
        slots = sorted(data.bookable_slots, key=lambda s: s.start)[:MAX_SLOTS_IN_ATTRIBUTES]
        return {
            "session_valid": data.auth_ok,
            "last_updated": data.last_success.isoformat(),
            "upcoming_slots": [s.as_dict() for s in slots],
        }


class EzFacilityMultiLaneSensor(_BaseLaneSensor):
    """Time slots where more than one lane is open at once.

    Useful for "swim together" planning: groups bookable slots by start
    time and reports how many distinct lanes have an opening then, plus
    total spare capacity across those lanes.
    """

    _attr_name = "Lap Lane Multi-Lane Openings"
    _attr_icon = "mdi:pool"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_multi_lane_openings"

    def _grouped(self):
        data = self.coordinator.data
        if not data:
            return []
        groups: dict[tuple[dt.datetime, dt.datetime], list] = collections.defaultdict(list)
        for slot in data.bookable_slots:
            groups[(slot.start, slot.end)].append(slot)
        results = []
        for (start, end), slots in groups.items():
            if len(slots) < 2:
                continue
            results.append(
                {
                    "start": start.isoformat(),
                    "end": end.isoformat(),
                    "lanes_open": len(slots),
                    "total_spots_left": sum(s.spots_left for s in slots),
                    "lanes": [s.as_dict() for s in slots],
                }
            )
        results.sort(key=lambda r: r["start"])
        return results

    @property
    def native_value(self):
        return len(self._grouped())

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        if not data:
            return {}
        return {
            "session_valid": data.auth_ok,
            "slots": self._grouped()[:MAX_SLOTS_IN_ATTRIBUTES],
        }
