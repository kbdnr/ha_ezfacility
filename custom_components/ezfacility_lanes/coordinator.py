"""Coordinator that periodically polls EZFacility for lap lane openings."""
from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import EzFacilityAuthError, EzFacilityClient, EzFacilityRequestError, LaneSlot, SessionConfig
from .const import (
    CONF_BASE_URL,
    CONF_CLIENT_ID,
    CONF_COOKIE,
    CONF_LANE_FILTER,
    CONF_LOCATION_ID,
    CONF_LOOKAHEAD_DAYS,
    DEFAULT_LANE_FILTER,
    DEFAULT_LOOKAHEAD_DAYS,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class LaneData:
    """Processed data handed to sensors."""

    slots: list[LaneSlot]
    bookable_slots: list[LaneSlot]
    last_success: dt.datetime
    auth_ok: bool


class EzFacilityCoordinator(DataUpdateCoordinator[LaneData]):
    """Fetches and caches lap lane availability."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, update_interval) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="EZFacility Lap Lanes",
            update_interval=update_interval,
        )
        self.entry = entry
        session = async_get_clientsession(hass)
        config = SessionConfig(
            base_url=entry.data[CONF_BASE_URL].rstrip("/"),
            cookie=entry.data[CONF_COOKIE],
            client_id=str(entry.data[CONF_CLIENT_ID]),
            location_id=str(entry.data[CONF_LOCATION_ID]),
            lane_name_filter=entry.options.get(CONF_LANE_FILTER, DEFAULT_LANE_FILTER),
        )
        self.client = EzFacilityClient(session, config)
        self.lookahead_days = entry.options.get(
            CONF_LOOKAHEAD_DAYS, DEFAULT_LOOKAHEAD_DAYS
        )

    async def _async_update_data(self) -> LaneData:
        today = dt.date.today()
        end_date = today + dt.timedelta(days=self.lookahead_days)

        try:
            slots = await self.client.async_get_lane_slots(today, end_date)
        except EzFacilityAuthError as err:
            # Don't hard-fail repeatedly; surface a clear, actionable state
            # so the user knows to re-run the cookie capture tool.
            _LOGGER.warning(
                "EZFacility session cookie appears to be expired: %s", err
            )
            return LaneData(slots=[], bookable_slots=[], last_success=dt.datetime.now(), auth_ok=False)
        except EzFacilityRequestError as err:
            raise UpdateFailed(f"Error talking to EZFacility: {err}") from err

        # only keep slots that are still in the future
        now = dt.datetime.now()
        future_slots = [s for s in slots if s.end > now]
        bookable = [s for s in future_slots if s.is_bookable]

        return LaneData(
            slots=future_slots,
            bookable_slots=bookable,
            last_success=dt.datetime.now(),
            auth_ok=True,
        )
