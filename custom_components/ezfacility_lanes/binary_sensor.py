"""Binary sensor flagging when the captured session cookie has expired."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorDeviceClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import EzFacilityCoordinator
from .sensor import _device_info


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities):
    coordinator: EzFacilityCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([EzFacilitySessionProblem(coordinator, entry)])


class EzFacilitySessionProblem(CoordinatorEntity[EzFacilityCoordinator], BinarySensorEntity):
    """On (problem) when the stored cookie is no longer valid.

    Wire an automation off this to notify you when it's time to re-run
    tools/capture_session.py and update the integration's cookie via the
    reconfigure/reauth flow.
    """

    _attr_name = "Lap Lane Session Expired"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:account-alert"

    def __init__(self, coordinator: EzFacilityCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_session_problem"
        self._attr_device_info = _device_info(entry)

    @property
    def is_on(self):
        if not self.coordinator.data:
            return False
        return not self.coordinator.data.auth_ok
