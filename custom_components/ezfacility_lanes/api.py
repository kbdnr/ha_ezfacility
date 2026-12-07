"""Thin client for the EZFacility self-service portal's public schedule.

The portal's Sessions page (e.g. https://YOURSUBDOMAIN.ezfacility.com/sessions)
is viewable without logging in, and the JSON endpoint it calls to fill the
calendar (/Sessions/FilterResults) answers anonymous requests too. That's all
this client uses -- no login, no cookies -- so there's nothing to expire.

Booking still happens in your own browser: sensors expose a link to the
Sessions page and you log in and book there as usual.

Be a good citizen: don't drop the scan interval below a few minutes. This is
a small facility's server, not a public API meant for polling.
"""
from __future__ import annotations

import datetime as dt
import logging
import re
from dataclasses import dataclass
from html import unescape

import aiohttp

_LOGGER = logging.getLogger(__name__)

# <input name="LocationId" type="radio" checked=checked value="16204" > ... Label text </label>
_LOCATION_RE = re.compile(
    r'<input[^>]*name="LocationId"[^>]*value="(\d+)"[^>]*>(.*?)</label>',
    re.DOTALL | re.IGNORECASE,
)
_TAG_RE = re.compile(r"<[^>]+>")


class EzFacilityRequestError(Exception):
    """Raised for any request failure."""


@dataclass
class LaneSlot:
    """A single lap-lane time slot as reported by the portal."""

    reservation_id: int
    reservation_type: str  # e.g. "Lap Lane 1"
    resource_name: str  # e.g. "Lane 1"
    start: dt.datetime  # naive, in the facility's local time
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


def _parse_portal_datetime(value: str) -> dt.datetime:
    """Parse '2026-12-07T06:15:00.0000000' (.NET's 7-digit fractional seconds)."""
    return dt.datetime.fromisoformat(value.split(".", 1)[0])


class EzFacilityClient:
    """Minimal anonymous client for one portal."""

    def __init__(self, session: aiohttp.ClientSession, base_url: str) -> None:
        self._session = session
        self.base_url = base_url.rstrip("/")

    @property
    def sessions_url(self) -> str:
        """Page where a person can log in and book."""
        return f"{self.base_url}/sessions"

    async def async_get_locations(self) -> dict[str, str]:
        """Return {location_id: name} scraped from the public Sessions page."""
        try:
            async with self._session.get(
                self.sessions_url,
                headers=self._headers(),
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp:
                if resp.status != 200:
                    raise EzFacilityRequestError(f"HTTP {resp.status}")
                html = await resp.text()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise EzFacilityRequestError(str(err)) from err

        return {
            loc_id: " ".join(unescape(_TAG_RE.sub("", label)).split())
            for loc_id, label in _LOCATION_RE.findall(html)
        }

    async def async_get_lane_slots(
        self,
        location_id: str,
        start_date: dt.date,
        end_date: dt.date,
        lane_name_filter: str,
    ) -> list[LaneSlot]:
        """Fetch lap-lane slots for [start_date, end_date) in one request."""
        url = f"{self.base_url}/Sessions/FilterResults"
        headers = self._headers()
        headers["X-Requested-With"] = "XMLHttpRequest"
        headers["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"

        data = {
            "LocationId": location_id,
            "Sunday": "true",
            "Monday": "true",
            "Tuesday": "true",
            "Wednesday": "true",
            "Thursday": "true",
            "Friday": "true",
            "Saturday": "true",
            "StartTime": "12:00 AM",
            "EndTime": "12:00 AM",
            # "all types" / "all resources" (-1) mirrors what the portal sends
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
                url,
                headers=headers,
                data=data,
                timeout=aiohttp.ClientTimeout(total=30),
                allow_redirects=False,
            ) as resp:
                # The portal answers bad requests with a 302 to its error page
                if resp.status != 200:
                    raise EzFacilityRequestError(f"HTTP {resp.status}")
                if "json" not in resp.headers.get("Content-Type", ""):
                    raise EzFacilityRequestError("Portal returned a non-JSON response")
                payload = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise EzFacilityRequestError(str(err)) from err

        return self._parse_slots(payload, lane_name_filter)

    @staticmethod
    def _parse_slots(payload: list[dict], lane_name_filter: str) -> list[LaneSlot]:
        name_filter = lane_name_filter.lower()
        slots: list[LaneSlot] = []
        for item in payload:
            reservation_type = item.get("reservationType") or ""
            if name_filter not in reservation_type.lower():
                continue
            try:
                slots.append(
                    LaneSlot(
                        reservation_id=int(item.get("id", 0)),
                        reservation_type=reservation_type,
                        resource_name=item.get("resourceName") or reservation_type,
                        start=_parse_portal_datetime(item["start"]),
                        end=_parse_portal_datetime(item["end"]),
                        class_size=int(item.get("classSize", 0)),
                        current_class_size=int(item.get("currentClassSize", 0)),
                        is_adjacent_non_bookable=bool(
                            item.get("isAdjacentNonBookable", False)
                        ),
                        is_booking_type=bool(item.get("isBookingType", True)),
                    )
                )
            except (KeyError, ValueError, TypeError) as err:
                _LOGGER.debug("Skipping malformed slot entry %s: %s", item, err)
        return slots

    def _headers(self) -> dict:
        return {
            "Accept": "*/*",
            "Referer": self.sessions_url,
            "Origin": self.base_url,
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
            ),
        }
