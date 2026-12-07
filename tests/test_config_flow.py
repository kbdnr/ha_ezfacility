"""Tests for the config and options flows."""
from __future__ import annotations

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ezfacility_lanes.const import DOMAIN

from .conftest import JSON_HEADERS, BASE_URL, SESSIONS_HTML


async def test_user_flow_single_location(hass, aioclient_mock, filter_results) -> None:
    aioclient_mock.get(f"{BASE_URL}/sessions", text=SESSIONS_HTML)
    aioclient_mock.post(f"{BASE_URL}/Sessions/FilterResults", json=filter_results, headers=JSON_HEADERS)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"base_url": BASE_URL + "/ ", "lane_name_filter": "Lap Lane"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Mountain Park Homeowners Association"
    assert result["data"] == {
        "base_url": BASE_URL,
        "lane_name_filter": "Lap Lane",
        "location_id": "16204",
    }


async def test_user_flow_multiple_locations(hass, aioclient_mock, filter_results) -> None:
    html = SESSIONS_HTML + SESSIONS_HTML.replace("16204", "99").replace(
        "Mountain Park Homeowners Association", "Annex"
    )
    aioclient_mock.get(f"{BASE_URL}/sessions", text=html)
    aioclient_mock.post(f"{BASE_URL}/Sessions/FilterResults", json=filter_results, headers=JSON_HEADERS)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"base_url": BASE_URL}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "location"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"location_id": "99"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Annex"


async def test_user_flow_errors(hass, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE_URL}/sessions", text="<html>not ezfacility</html>")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"base_url": BASE_URL}
    )
    assert result["errors"] == {"base": "no_locations"}

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE_URL}/sessions", status=500)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"base_url": BASE_URL}
    )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_options_flow(hass, aioclient_mock, filter_results) -> None:
    aioclient_mock.post(f"{BASE_URL}/Sessions/FilterResults", json=filter_results, headers=JSON_HEADERS)
    entry = MockConfigEntry(
        domain=DOMAIN, data={"base_url": BASE_URL, "location_id": "16204"}
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"lookahead_days": 3, "party_size": 1, "lane_name_filter": "Lap Lane", "scan_interval_minutes": 15},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["scan_interval_minutes"] == 15
