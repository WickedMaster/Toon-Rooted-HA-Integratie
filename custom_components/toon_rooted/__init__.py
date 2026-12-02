"""Toon (geroot): de geroote Toon rechtstreeks in Home Assistant, zonder Eneco-account of cloud."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ToonApi
from .const import DEFAULT_PORT
from .coordinator import ToonCoordinator

PLATFORMS = [Platform.CLIMATE, Platform.SENSOR, Platform.BINARY_SENSOR, Platform.SWITCH, Platform.NUMBER]

type ToonConfigEntry = ConfigEntry[ToonCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: ToonConfigEntry) -> bool:
    api = ToonApi(async_get_clientsession(hass), entry.data[CONF_HOST], entry.data.get(CONF_PORT, DEFAULT_PORT))
    coordinator = ToonCoordinator(hass, api, entry.title)
    coordinator.config_entry = entry
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ToonConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
