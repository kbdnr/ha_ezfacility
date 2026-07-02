"""Thin client for the EZFacility self-service portal's internal JSON endpoints.

This talks to the *same* endpoints your own browser calls when you view the
Sessions/schedule page while logged in to your gym's self-service portal
(e.g. https://YOURSUBDOMAIN.ezfacility.com). It does not touch the login form
or reCAPTCHA at all -- it expects to be handed an already-authenticated
session cookie (see tools/capture_session.py) and simply re-uses it to poll
for lap lane availability, exactly like your browser tab would if you left
it open and hit refresh periodically.

Be a good citizen: don't drop the scan interval below a few minutes. This is
a small facility's server, not a public API meant for polling.
"""
from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass, field

import aiohttp

_LOGGER = logging.getLogger(__name__)


class EzFacilityAuthError(Exception):
    """Raised when the stored session cookie is no longer valid."""


class EzFacilityRequestError(Exception):
    """Raised for any other request failure."""


@dataclass
class LaneSlot:
    """A single lap-lane time slot as reported by the portal."""

    reservation_type: str  # e.g. "Lap Lane 1"
    resource_name: str  # e.g. "Lane 1"
    resource_id: int
    start: dt.datetime
    end: dt.datetime
    class_size: int
    current_class_size: int
    is_adjacent_non_bookable: bool
    is_booking_type: bool

    @property
    def spots_left(self) -> int:
        return max(self.class_size - self.current_class_size, 0)

    @property
    def is_bookable(self) -> bool:
        return (
            self.is_booking_type
            and not self.is_adjacent_non_bookable
            and self.spots_left > 0
        )

    def as_dict(self) -> dict:
        return {
            "lane": self.resource_name,
            "reservation_type": self.reservation_type,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "class_size": self.class_size,
            "spots_left": self.spots_left,
            "bookable": self.is_bookable,
        }


@dataclass
class SessionConfig:
    base_url: str
    cookie: str
    client_id: str
    location_id: str
    lane_name_filter: str = "Lap Lane"


class EzFacilityClient:
    """Minimal client that reuses a captured browser session cookie."""

    def __init__(self, session: aiohttp.ClientSession, config: SessionConfig) -> None:
        self._session = session
        self._config = config

    async def async_check_session(self) -> bool:
        """Return True if the stored cookie still represents a valid login."""
        url = f"{self._config.base_url}/Login/CheckSession"
        headers = self._headers()
        try:
            async with self._session.get(url, headers=headers, timeout=15) as resp:
                if resp.status != 200:
                    return False
                text = await resp.text()
                return text.strip().lower() == "true"
        except aiohttp.ClientError as err:
            raise EzFacilityRequestError(str(err)) from err

    async def async_get_lane_slots(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[LaneSlot]:
        """Fetch and filter lap-lane slots for the given date range.

        The portal's FilterResults endpoint appears to accept a date range
        directly, but to be safe (and match exactly what the browser sends)
        this walks day by day and merges results.
        """
        all_slots: list[LaneSlot] = []
        current = start_date
        while current < end_date:
            day_end = current + dt.timedelta(days=1)
            slots = await self._async_get_day(current, day_end)
            all_slots.extend(slots)
            current = day_end
        return all_slots

    async def _async_get_day(
        self, start_date: dt.date, end_date: dt.date
    ) -> list[LaneSlot]:
        url = f"{self._config.base_url}/Sessions/FilterResults"
        headers = self._headers()
        headers["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"

        data = {
            "ClientId": self._config.client_id,
            "LocationId": self._config.location_id,
            "Sunday": "true",
            "Monday": "true",
            "Tuesday": "true",
            "Wednesday": "true",
            "Thursday": "true",
            "Friday": "true",
            "Saturday": "true",
            "StartTime": "12:00 AM",
            "EndTime": "12:00 AM",
            # NOTE: selecting "all types" (-1) mirrors what the portal sends
            # by default; we filter down to lap lanes client-side below.
            "ReservationTypes[0].Selected": "true",
            "ReservationTypes[0].Id": "-1",
            "Resources[0].Selected": "true",
            "Resources[0].Id": "-1",
            "StartDate": start_date.isoformat(),
            "EndDate": end_date.isoformat(),
        }

        try:
            async with self._session.post(
                url, headers=headers, data=data, timeout=20
            ) as resp:
                if resp.status in (401, 403):
                    raise EzFacilityAuthError("Session cookie rejected")
                if resp.status != 200:
                    raise EzFacilityRequestError(f"HTTP {resp.status}")

                content_type = resp.headers.get("Content-Type", "")
                if "json" not in content_type:
                    # Portal redirected us to an HTML login page -> cookie is dead
                    raise EzFacilityAuthError(
                        "Got non-JSON response; session likely expired"
                    )

                payload = await resp.json(content_type=None)
        except aiohttp.ClientError as err:
            raise EzFacilityRequestError(str(err)) from err

        return self._parse_slots(payload)

    def _parse_slots(self, payload: list[dict]) -> list[LaneSlot]:
        name_filter = self._config.lane_name_filter.lower()
        slots: list[LaneSlot] = []
        for item in payload:
            reservation_type = item.get("reservationType") or ""
            if name_filter not in reservation_type.lower():
                continue
            try:
                slots.append(
                    LaneSlot(
                        reservation_type=reservation_type,
                        resource_name=item.get("resourceName", reservation_type),
                        resource_id=item.get("resourceId", 0),
                        start=dt.datetime.fromisoformat(item["start"]),
                        end=dt.datetime.fromisoformat(item["end"]),
                        class_size=int(item.get("classSize", 0)),
                        current_class_size=int(item.get("currentClassSize", 0)),
                        is_adjacent_non_bookable=bool(
                            item.get("isAdjacentNonBookable", False)
                        ),
                        is_booking_type=bool(item.get("isBookingType", True)),
                    )
                )
            except (KeyError, ValueError) as err:
                _LOGGER.debug("Skipping malformed slot entry %s: %s", item, err)
        return slots

    def _headers(self) -> dict:
        return {
            "Accept": "*/*",
            "X-Requested-With": "XMLHttpRequest",
            "Cookie": self._config.cookie,
            "Referer": f"{self._config.base_url}/Sessions",
            "Origin": self._config.base_url,
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
            ),
        }
