"""Toon toevoegen: IP-adres invullen, de integratie controleert of het een geroote Toon is."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ToonApi, ToonError
from .const import DEFAULT_PORT, DOMAIN


class ToonConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip().removeprefix("http://").rstrip("/")
            port = int(user_input.get(CONF_PORT, DEFAULT_PORT))
            await self.async_set_unique_id(f"{host}:{port}")
            self._abort_if_unique_id_configured()
            try:
                await ToonApi(async_get_clientsession(self.hass), host, port).thermostat()
            except ToonError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(title=f"Toon {host}", data={CONF_HOST: host, CONF_PORT: port})
        schema = vol.Schema({
            vol.Required(CONF_HOST, default=(user_input or {}).get(CONF_HOST, "")): str,
            vol.Optional(CONF_PORT, default=DEFAULT_PORT): int,
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
