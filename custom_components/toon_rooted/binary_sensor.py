"""Aan/uit-sensoren: brander, warm water, ketelstoring, vakantie en rookmelders."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ToonConfigEntry
from .const import PROG_HOLIDAY, PROG_MANUALHOLIDAY
from .entity import ToonEntity


def _i(v, d=0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return d


def _fault(t: dict) -> bool:
    return _i(t.get("hasBoilerFault")) == 1 or _i(t.get("otCommError")) == 1 or _i(t.get("errorFound"), 255) not in (255, 0)


THERM = {
    "heating": (BinarySensorDeviceClass.HEAT, lambda t: _i(t.get("burnerInfo")) in (1, 3)),
    "hot_water": (BinarySensorDeviceClass.HEAT, lambda t: _i(t.get("burnerInfo")) == 2),
    "boiler_fault": (BinarySensorDeviceClass.PROBLEM, _fault),
    "holiday": (None, lambda t: _i(t.get("activeState")) == 4 or _i(t.get("programState")) in (PROG_HOLIDAY, PROG_MANUALHOLIDAY)),
}


async def async_setup_entry(hass: HomeAssistant, entry: ToonConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    c = entry.runtime_data
    ents: list[BinarySensorEntity] = [ToonThermBinary(c, k) for k in THERM]
    for u in c.data.get("smoke", {}):
        ents += [ToonSmoke(c, u, "connected"), ToonSmoke(c, u, "battery_low")]
    async_add_entities(ents)


class ToonThermBinary(ToonEntity, BinarySensorEntity):
    def __init__(self, coordinator, key: str) -> None:
        super().__init__(coordinator, key)
        self._key = key
        self._attr_translation_key = key
        self._attr_device_class = THERM[key][0]
        if key == "boiler_fault":
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def is_on(self) -> bool:
        return THERM[self._key][1](self.therm)


class ToonSmoke(ToonEntity, BinarySensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, uuid: str, kind: str) -> None:
        super().__init__(coordinator, f"smoke_{uuid}_{kind}")
        self._uuid, self._kind = uuid, kind
        self._attr_translation_key = f"smoke_{kind}"
        self._attr_translation_placeholders = {"name": coordinator.data["smoke"][uuid]["name"]}
        self._attr_device_class = BinarySensorDeviceClass.CONNECTIVITY if kind == "connected" else BinarySensorDeviceClass.BATTERY

    @property
    def is_on(self) -> bool | None:
        s = self.coordinator.data.get("smoke", {}).get(self._uuid)
        if not s:
            return None
        if self._kind == "connected":
            return s["connected"]
        b = s.get("battery")
        return None if b is None else (b == 255 or b < 15)
