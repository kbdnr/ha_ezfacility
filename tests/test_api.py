"""Tests for the portal client."""
from __future__ import annotations

import datetime as dt

import pytest
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.ezfacility_lanes.api import EzFacilityClient, EzFacilityRequestError

from .conftest import JSON_HEADERS, BASE_URL, SESSIONS_HTML


async def test_get_locations(hass, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE_URL}/sessions", text=SESSIONS_HTML)
    client = EzFacilityClient(async_get_clientsession(hass), BASE_URL + "/")
    assert await client.async_get_locations() == {
        "16204": "Mountain Park Homeowners Association"
    }


async def test_get_lane_slots_filters_and_parses(hass, aioclient_mock, filter_results) -> None:
    aioclient_mock.post(f"{BASE_URL}/Sessions/FilterResults", json=filter_results, headers=JSON_HEADERS)
    client = EzFacilityClient(async_get_clientsession(hass), BASE_URL)

    slots = await client.async_get_lane_slots(
        "16204", dt.date(2026, 12, 7), dt.date(2026, 12, 8), "Lap Lane"
    )

    assert len(slots) == 9  # the AQUAFIT and key fob entries are dropped
    first = slots[0]
    assert first.resource_name == "Lane 1"
    assert first.start == dt.datetime(2026, 12, 7, 6, 15)
    assert first.end == dt.datetime(2026, 12, 7, 7, 0)
    assert first.spots_left == 0 and not first.is_bookable
    assert slots[2].spots_left == 1 and slots[2].is_bookable

    sent = aioclient_mock.mock_calls[0][2]
    assert sent["LocationId"] == "16204"
    assert sent["StartDate"] == "2026-12-07"
    assert sent["EndDate"] == "2026-12-08"


async def test_error_redirect_raises(hass, aioclient_mock) -> None:
    # bad requests get a 302 to /errors rather than a 4xx
    aioclient_mock.post(f"{BASE_URL}/Sessions/FilterResults", status=302, text="Object moved")
    client = EzFacilityClient(async_get_clientsession(hass), BASE_URL)
    with pytest.raises(EzFacilityRequestError):
        await client.async_get_lane_slots("16204", dt.date(2026, 12, 7), dt.date(2026, 12, 8), "Lap Lane")
