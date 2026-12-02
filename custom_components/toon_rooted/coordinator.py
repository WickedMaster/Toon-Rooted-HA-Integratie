"""Haalt alle gegevens van de Toon op. Snel (thermostaat, verbruik, water, stekkers) en elke minuut de rest."""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ToonApi, ToonError, parse_zwave
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN, SLOW_INTERVAL

_LOGGER = logging.getLogger(__name__)


class ToonCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    def __init__(self, hass: HomeAssistant, api: ToonApi, name: str) -> None:
        super().__init__(hass, _LOGGER, name=f"{DOMAIN} {name}", update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL))
        self.api = api
        self._slow_at = 0.0
        self._slow: dict[str, Any] = {"states": {}, "meters": {}, "sensors": None}

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            therm = await self.api.thermostat()
        except ToonError as err:
            raise UpdateFailed(str(err)) from err
        usage, water, zw = await asyncio.gather(self.api.usage(), self.api.water(), self.api.zwave())
        if time.monotonic() - self._slow_at >= SLOW_INTERVAL:
            states, meters, sensors = await asyncio.gather(
                self._safe(self.api.states(), {}), self.api.meters(), self.api.sensors())
            self._slow = {"states": states or self._slow["states"], "meters": meters or self._slow["meters"], "sensors": sensors}
            self._slow_at = time.monotonic()
        plugs, smoke = parse_zwave(zw)
        return {"therm": therm, "usage": usage, "water": water, "plugs": plugs, "smoke": smoke, **self._slow}

    @staticmethod
    async def _safe(coro, default):
        try:
            return await coro
        except ToonError:
            return default

    def refresh_slow_soon(self) -> None:
        self._slow_at = 0.0

    def remember_state(self, idx: int, value: float) -> None:
        self._slow.setdefault("states", {})[idx] = value
