"""Config flow for EZFacility Lap Lanes."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import EzFacilityClient, EzFacilityRequestError
from .const import (
    CONF_BASE_URL,
    CONF_LANE_FILTER,
    CONF_LOCATION_ID,
    CONF_LOOKAHEAD_DAYS,
    CONF_PARTY_SIZE,
    CONF_SCAN_INTERVAL_MINUTES,
    DEFAULT_BASE_URL,
    DEFAULT_LANE_FILTER,
    DEFAULT_LOOKAHEAD_DAYS,
    DEFAULT_PARTY_SIZE,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    MIN_SCAN_INTERVAL_MINUTES,
)

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_BASE_URL, default=DEFAULT_BASE_URL): str,
        vol.Optional(CONF_LANE_FILTER, default=DEFAULT_LANE_FILTER): str,
    }
)


class EzFacilityConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._user_input: dict[str, Any] = {}
        self._locations: dict[str, str] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_BASE_URL] = user_input[CONF_BASE_URL].strip().rstrip("/")
            client = EzFacilityClient(
                async_get_clientsession(self.hass), user_input[CONF_BASE_URL]
            )
            try:
                self._locations = await client.async_get_locations()
            except EzFacilityRequestError:
                errors["base"] = "cannot_connect"
            else:
                if not self._locations:
                    errors["base"] = "no_locations"
                else:
                    self._user_input = user_input
                    if len(self._locations) == 1:
                        return await self._async_create(next(iter(self._locations)))
                    return await self.async_step_location()

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_SCHEMA, errors=errors
        )

    async def async_step_location(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return await self._async_create(user_input[CONF_LOCATION_ID])

        return self.async_show_form(
            step_id="location",
            data_schema=vol.Schema(
                {vol.Required(CONF_LOCATION_ID): vol.In(self._locations)}
            ),
        )

    async def _async_create(self, location_id: str) -> ConfigFlowResult:
        base_url = self._user_input[CONF_BASE_URL]
        await self.async_set_unique_id(f"{base_url.lower()}_{location_id}")
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=self._locations.get(location_id, base_url),
            data={**self._user_input, CONF_LOCATION_ID: location_id},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return EzFacilityOptionsFlow()


class EzFacilityOptionsFlow(OptionsFlow):
    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_LOOKAHEAD_DAYS,
                    default=options.get(CONF_LOOKAHEAD_DAYS, DEFAULT_LOOKAHEAD_DAYS),
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=30)),
                vol.Optional(
                    CONF_PARTY_SIZE,
                    default=options.get(CONF_PARTY_SIZE, DEFAULT_PARTY_SIZE),
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=10)),
                vol.Optional(
                    CONF_LANE_FILTER,
                    default=options.get(
                        CONF_LANE_FILTER,
                        self.config_entry.data.get(CONF_LANE_FILTER, DEFAULT_LANE_FILTER),
                    ),
                ): str,
                vol.Optional(
                    CONF_SCAN_INTERVAL_MINUTES,
                    default=options.get(
                        CONF_SCAN_INTERVAL_MINUTES, DEFAULT_SCAN_INTERVAL_MINUTES
                    ),
                ): vol.All(
                    vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL_MINUTES, max=120)
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
