"""Coordinator that periodically polls EZFacility for lap lane openings."""
from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import EzFacilityClient, EzFacilityRequestError, LaneSlot
from .const import (
    CONF_BASE_URL,
    CONF_LANE_FILTER,
    CONF_LOCATION_ID,
    CONF_LOOKAHEAD_DAYS,
    CONF_PARTY_SIZE,
    CONF_SCAN_INTERVAL_MINUTES,
    DEFAULT_LANE_FILTER,
    DEFAULT_LOOKAHEAD_DAYS,
    DEFAULT_PARTY_SIZE,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    EVENT_NEW_SHARED_OPENINGS,
    MAX_SLOTS_IN_EVENT,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class LaneData:
    """Processed data handed to sensors."""

    slots: list[LaneSlot]
    bookable_slots: list[LaneSlot]
    shared_slots: list[LaneSlot]  # bookable with room for the whole party in one lane
    last_success: dt.datetime


class EzFacilityCoordinator(DataUpdateCoordinator[LaneData]):
    """Fetches and caches lap lane availability."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name="EZFacility Lap Lanes",
            update_interval=dt.timedelta(
                minutes=entry.options.get(
                    CONF_SCAN_INTERVAL_MINUTES, DEFAULT_SCAN_INTERVAL_MINUTES
                )
            ),
        )
        self.client = EzFacilityClient(
            async_get_clientsession(hass), entry.data[CONF_BASE_URL]
        )
        self.location_id = str(entry.data[CONF_LOCATION_ID])
        self.lane_name_filter = entry.options.get(
            CONF_LANE_FILTER, entry.data.get(CONF_LANE_FILTER, DEFAULT_LANE_FILTER)
        )
        self.lookahead_days = entry.options.get(
            CONF_LOOKAHEAD_DAYS, DEFAULT_LOOKAHEAD_DAYS
        )
        self.party_size = entry.options.get(CONF_PARTY_SIZE, DEFAULT_PARTY_SIZE)
        self._seen_shared: set[tuple[str, dt.datetime]] | None = None

    async def _async_update_data(self) -> LaneData:
        now = dt_util.now()
        today = now.date()
        end_date = today + dt.timedelta(days=self.lookahead_days)

        try:
            slots = await self.client.async_get_lane_slots(
                self.location_id, today, end_date, self.lane_name_filter
            )
        except EzFacilityRequestError as err:
            raise UpdateFailed(f"Error talking to EZFacility: {err}") from err

        # The portal reports naive local times; assume the facility shares
        # Home Assistant's time zone (true for a home's own HOA).
        tz = dt_util.get_default_time_zone()
        for slot in slots:
            slot.start = slot.start.replace(tzinfo=tz)
            slot.end = slot.end.replace(tzinfo=tz)

        # only keep slots that haven't started yet -- too late to book otherwise
        future_slots = sorted((s for s in slots if s.start > now), key=lambda s: s.start)
        bookable = [s for s in future_slots if s.is_bookable]
        shared = [s for s in bookable if s.spots_left >= self.party_size]

        self._fire_new_shared_event(shared)

        return LaneData(
            slots=future_slots,
            bookable_slots=bookable,
            shared_slots=shared,
            last_success=now,
        )

    def _fire_new_shared_event(self, shared: list[LaneSlot]) -> None:
        """Fire EVENT_NEW_SHARED_OPENINGS for shared slots not seen last poll.

        Covers both a newly published day and a cancellation that frees a
        lane. Done here rather than in an automation template because sensor
        attributes are capped and would miss slots far down the list.
        """
        keys = {(s.resource_name, s.start) for s in shared}
        previous, self._seen_shared = self._seen_shared, keys
        if previous is None:
            return  # first poll after startup: everything is "new", stay quiet

        new = [s for s in shared if (s.resource_name, s.start) not in previous]
        if new:
            self.hass.bus.async_fire(
                EVENT_NEW_SHARED_OPENINGS,
                {
                    "entry_id": self.config_entry.entry_id,
                    "count": len(new),
                    "party_size": self.party_size,
                    "booking_url": self.client.sessions_url,
                    "slots": [s.as_dict() for s in new[:MAX_SLOTS_IN_EVENT]],
                },
            )
