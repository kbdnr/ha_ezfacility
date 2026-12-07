"""Sensors for EZFacility lap lane openings."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import EzFacilityConfigEntry
from .const import DOMAIN, MAX_SLOTS_IN_ATTRIBUTES
from .coordinator import EzFacilityCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EzFacilityConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            EzFacilityOpeningsSensor(coordinator, entry),
            EzFacilitySharedLaneSensor(coordinator, entry),
        ]
    )


class _BaseLaneSensor(CoordinatorEntity[EzFacilityCoordinator], SensorEntity):
    _attr_icon = "mdi:pool"

    def __init__(self, coordinator: EzFacilityCoordinator, entry: EzFacilityConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="EZFacility Lap Lanes",
            manufacturer="EZFacility (unofficial)",
            model="Public schedule poller",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=coordinator.client.sessions_url,
        )

    def _common_attributes(self) -> dict:
        return {
            # open this to log in and book -- the portal has no per-slot links
            "booking_url": self.coordinator.client.sessions_url,
            "last_updated": self.coordinator.data.last_success.isoformat(),
        }


class EzFacilityOpeningsSensor(_BaseLaneSensor):
    """Total number of bookable lap-lane slots in the lookahead window."""

    _attr_name = "Lap Lane Openings"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_lane_openings"

    @property
    def native_value(self):
        return len(self.coordinator.data.bookable_slots)

    @property
    def extra_state_attributes(self):
        slots = self.coordinator.data.bookable_slots[:MAX_SLOTS_IN_ATTRIBUTES]
        return {
            **self._common_attributes(),
            "upcoming_slots": [s.as_dict() for s in slots],
        }


class EzFacilitySharedLaneSensor(_BaseLaneSensor):
    """Lane slots with room for the whole party in the *same* lane.

    For "swim together" planning: a lane with class size 2 and nobody
    booked can be shared; two lanes with one spot each can't.
    """

    _attr_name = "Lap Lane Shared Openings"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_shared_lane_openings"

    @property
    def native_value(self):
        return len(self.coordinator.data.shared_slots)

    @property
    def extra_state_attributes(self):
        slots = self.coordinator.data.shared_slots[:MAX_SLOTS_IN_ATTRIBUTES]
        return {
            **self._common_attributes(),
            "party_size": self.coordinator.party_size,
            "slots": [s.as_dict() for s in slots],
        }
