"""End-to-end: set up the entry against mocked portal data and read the sensors."""
from __future__ import annotations

import pytest
from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from custom_components.ezfacility_lanes.const import DOMAIN, EVENT_NEW_SHARED_OPENINGS

from .conftest import JSON_HEADERS, BASE_URL


@pytest.fixture
async def setup_entry(hass, aioclient_mock, filter_results, freezer):
    await hass.config.async_set_time_zone("America/Los_Angeles")
    freezer.move_to("2026-12-07 06:30:00-08:00")  # 06:15 slots have started
    aioclient_mock.post(f"{BASE_URL}/Sessions/FilterResults", json=filter_results, headers=JSON_HEADERS)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"base_url": BASE_URL, "location_id": "16204", "lane_name_filter": "Lap Lane"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_sensors(hass, setup_entry) -> None:
    assert setup_entry.state is ConfigEntryState.LOADED

    openings = hass.states.get("sensor.ezfacility_lap_lanes_lap_lane_openings")
    # 06:15 Lane 3 has a spot but has already started; 08:15 Lane 1 + 09:15 Lanes 1 & 2 remain
    assert openings.state == "3"
    slots = openings.attributes["upcoming_slots"]
    assert [(s["lane"], s["start"]) for s in slots] == [
        ("Lane 1", "2026-12-07T08:15:00-08:00"),
        ("Lane 1", "2026-12-07T09:15:00-08:00"),
        ("Lane 2", "2026-12-07T09:15:00-08:00"),
    ]
    assert openings.attributes["booking_url"] == f"{BASE_URL}/sessions"

    shared = hass.states.get("sensor.ezfacility_lap_lanes_lap_lane_shared_openings")
    # 08:15 Lane 1 has only one spot, so only the emptied 09:15 lanes count
    assert shared.state == "2"
    assert shared.attributes["party_size"] == 2
    assert [(s["lane"], s["start"], s["spots_left"]) for s in shared.attributes["slots"]] == [
        ("Lane 1", "2026-12-07T09:15:00-08:00", 2),
        ("Lane 2", "2026-12-07T09:15:00-08:00", 2),
    ]


async def test_unload(hass, setup_entry) -> None:
    assert await hass.config_entries.async_unload(setup_entry.entry_id)
    assert setup_entry.state is ConfigEntryState.NOT_LOADED


async def test_new_shared_opening_event(hass, aioclient_mock, setup_entry, filter_results) -> None:
    events = async_capture_events(hass, EVENT_NEW_SHARED_OPENINGS)
    coordinator = setup_entry.runtime_data

    # startup poll already happened and stayed quiet; an unchanged poll is quiet too
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert events == []

    # someone cancels: 08:15 Lane 1 goes from 1 spot to 2
    for item in filter_results:
        if item["start"].startswith("2026-12-07T08:15") and item["resourceName"] == "Lane 1":
            item["currentClassSize"] = 0
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{BASE_URL}/Sessions/FilterResults", json=filter_results, headers=JSON_HEADERS)
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert len(events) == 1
    data = events[0].data
    assert data["count"] == 1
    assert data["booking_url"] == f"{BASE_URL}/sessions"
    assert [(s["lane"], s["start"]) for s in data["slots"]] == [
        ("Lane 1", "2026-12-07T08:15:00-08:00")
    ]
    assert hass.states.get("sensor.ezfacility_lap_lanes_lap_lane_shared_openings").state == "3"
