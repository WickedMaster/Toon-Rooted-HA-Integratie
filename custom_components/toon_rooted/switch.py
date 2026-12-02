"""Schakelaars: programma aan/uit en de slimme stekkers (Z-Wave) van de Toon."""
from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ToonConfigEntry
from .api import ToonError
from .const import PROG_MANUAL
from .entity import ToonEntity


async def async_setup_entry(hass: HomeAssistant, entry: ToonConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    c = entry.runtime_data
    async_add_entities([ToonProgramSwitch(c)] + [ToonPlugSwitch(c, u) for u in c.data.get("plugs", {})])


class ToonProgramSwitch(ToonEntity, SwitchEntity):
    _attr_translation_key = "program"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "program")

    @property
    def is_on(self) -> bool:
        try:
            return int(self.therm.get("programState") or 0) != PROG_MANUAL
        except (TypeError, ValueError):
            return False

    async def _set(self, on: bool) -> None:
        try:
            await self.coordinator.api.change_scheme(1 if on else 0)
        except ToonError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)


class ToonPlugSwitch(ToonEntity, SwitchEntity):
    _attr_device_class = SwitchDeviceClass.OUTLET
    _attr_translation_key = "plug"

    def __init__(self, coordinator, uuid: str) -> None:
        super().__init__(coordinator, f"plug_{uuid}")
        self._uuid = uuid
        self._attr_translation_placeholders = {"name": coordinator.data["plugs"][uuid]["name"]}
        self._pending: bool | None = None

    @property
    def _p(self) -> dict:
        return self.coordinator.data.get("plugs", {}).get(self._uuid) or {}

    @property
    def available(self) -> bool:
        return super().available and bool(self._p.get("connected"))

    @property
    def is_on(self) -> bool:
        return self._pending if self._pending is not None else bool(self._p.get("on"))

    def _handle_coordinator_update(self) -> None:
        self._pending = None
        super()._handle_coordinator_update()

    async def _set(self, on: bool) -> None:
        try:
            await self.coordinator.api.plug(self._uuid, on)
        except ToonError as err:
            raise HomeAssistantError(str(err)) from err
        self._pending = on
        self.async_write_ha_state()
        await asyncio.sleep(1)
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
