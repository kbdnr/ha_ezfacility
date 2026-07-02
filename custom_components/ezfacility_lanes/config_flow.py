"""Config flow for EZFacility Lap Lanes."""
from __future__ import annotations

import datetime as dt
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import EzFacilityClient, SessionConfig
from .const import (
    CONF_BASE_URL,
    CONF_CLIENT_ID,
    CONF_COOKIE,
    CONF_LANE_FILTER,
    CONF_LOCATION_ID,
    CONF_LOOKAHEAD_DAYS,
    DEFAULT_LANE_FILTER,
    DEFAULT_LOOKAHEAD_DAYS,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    MIN_SCAN_INTERVAL_MINUTES,
)

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_BASE_URL, description={"suggested_value": "https://yourgym.ezfacility.com"}): str,
        vol.Required(CONF_COOKIE): str,
        vol.Required(CONF_CLIENT_ID): str,
        vol.Required(CONF_LOCATION_ID): str,
        vol.Optional(CONF_LANE_FILTER, default=DEFAULT_LANE_FILTER): str,
    }
)


async def _validate(hass: HomeAssistant, data: dict) -> None:
    """Raise InvalidAuth if the cookie doesn't work."""
    session = async_get_clientsession(hass)
    config = SessionConfig(
        base_url=data[CONF_BASE_URL].rstrip("/"),
        cookie=data[CONF_COOKIE],
        client_id=str(data[CONF_CLIENT_ID]),
        location_id=str(data[CONF_LOCATION_ID]),
        lane_name_filter=data.get(CONF_LANE_FILTER, DEFAULT_LANE_FILTER),
    )
    client = EzFacilityClient(session, config)
    ok = await client.async_check_session()
    if not ok:
        raise InvalidAuth


class InvalidAuth(Exception):
    """Cookie is not valid / session expired."""


class EzFacilityConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._reauth_entry: config_entries.ConfigEntry | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                await _validate(self.hass, user_input)
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except aiohttp.ClientError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    title=f"EZFacility ({user_input[CONF_BASE_URL]})",
                    data=user_input,
                )
        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_SCHEMA, errors=errors
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]):
        self._reauth_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            assert self._reauth_entry is not None
            new_data = {**self._reauth_entry.data, CONF_COOKIE: user_input[CONF_COOKIE]}
            try:
                await _validate(self.hass, new_data)
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            else:
                self.hass.config_entries.async_update_entry(
                    self._reauth_entry, data=new_data
                )
                await self.hass.config_entries.async_reload(
                    self._reauth_entry.entry_id
                )
                return self.async_abort(reason="reauth_successful")
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_COOKIE): str}),
            errors=errors,
        )

    @staticmethod
    def async_get_options_flow(config_entry):
        return EzFacilityOptionsFlow(config_entry)


class EzFacilityOptionsFlow(config_entries.OptionsFlow):
    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self.config_entry = config_entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_LOOKAHEAD_DAYS,
                    default=options.get(CONF_LOOKAHEAD_DAYS, DEFAULT_LOOKAHEAD_DAYS),
                ): vol.All(int, vol.Range(min=1, max=30)),
                vol.Optional(
                    CONF_LANE_FILTER,
                    default=options.get(CONF_LANE_FILTER, DEFAULT_LANE_FILTER),
                ): str,
                vol.Optional(
                    "scan_interval_minutes",
                    default=options.get(
                        "scan_interval_minutes", DEFAULT_SCAN_INTERVAL_MINUTES
                    ),
                ): vol.All(int, vol.Range(min=MIN_SCAN_INTERVAL_MINUTES, max=120)),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
