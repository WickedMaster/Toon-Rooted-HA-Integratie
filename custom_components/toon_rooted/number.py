"""Temperatuur van de standen Comfort, Thuis, Slapen en Weg (net als in de app onder het potloodje)."""
from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ToonConfigEntry
from .api import ToonError
from .const import MAX_TEMP, MIN_TEMP, TEMP_STEP
from .entity import ToonEntity

KEYS = {0: "comfort", 1: "home", 2: "sleep", 3: "away"}


async def async_setup_entry(hass: HomeAssistant, entry: ToonConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    c = entry.runtime_data
    async_add_entities([ToonStateTemp(c, i) for i in KEYS])


class ToonStateTemp(ToonEntity, NumberEntity):
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = MIN_TEMP
    _attr_native_max_value = MAX_TEMP
    _attr_native_step = TEMP_STEP
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, idx: int) -> None:
        super().__init__(coordinator, f"state_temp_{KEYS[idx]}")
        self._idx = idx
        self._attr_translation_key = f"state_temp_{KEYS[idx]}"

    @property
    def native_value(self) -> float | None:
        return (self.coordinator.data.get("states") or {}).get(self._idx)

    async def async_set_native_value(self, value: float) -> None:
        try:
            await self.coordinator.api.set_state_temps({self._idx: value})
        except ToonError as err:
            raise HomeAssistantError(str(err)) from err
        self.coordinator.data.setdefault("states", {})[self._idx] = value
        self.coordinator.remember_state(self._idx, value)
        self.async_write_ha_state()
        self.coordinator.refresh_slow_soon()
        await self.coordinator.async_request_refresh()
