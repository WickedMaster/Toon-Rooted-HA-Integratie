"""Sensoren: temperatuur, verbruik, meterstanden (voor het Energie-dashboard), water, luchtkwaliteit en stekkers."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import (
    CONCENTRATION_PARTS_PER_BILLION, CONCENTRATION_PARTS_PER_MILLION, PERCENTAGE, EntityCategory, UnitOfEnergy,
    UnitOfPower, UnitOfTemperature, UnitOfVolume, UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import ToonConfigEntry
from .const import PROG_MANUAL, STATE_NAMES
from .entity import ToonEntity

BOILER = {0: "off", 1: "heating", 2: "hot_water", 3: "preheating"}
PRESET_KEYS = {0: "comfort", 1: "home", 2: "sleep", 3: "away", 4: "holiday"}


def _n(v: Any, div: float = 1) -> float | None:
    try:
        f = float(v[0] if isinstance(v, list) else v)
    except (TypeError, ValueError):
        return None
    return round(f / div, 3) if f == f else None


def _u(d: dict, grp: str, key: str, div: float = 1) -> float | None:
    u = d.get("usage") or {}
    return _n((u.get(grp) or {}).get(key), div)


def _next_time(d: dict) -> datetime | None:
    t = d.get("therm") or {}
    try:
        nt = int(t.get("nextTime") or 0)
    except (TypeError, ValueError):
        return None
    if nt <= 0 or int(t.get("programState") or 0) == PROG_MANUAL:
        return None
    return dt_util.utc_from_timestamp(nt)


def _day_elec(d: dict) -> float | None:
    a, b = _u(d, "powerUsage", "dayUsage"), _u(d, "powerUsage", "dayLowUsage")
    return None if a is None and b is None else round(((a or 0) + (b or 0)) / 1000, 3)


@dataclass(frozen=True, kw_only=True)
class ToonSensorDesc(SensorEntityDescription):
    value_fn: Callable[[dict], Any]
    exists_fn: Callable[[dict], bool] = lambda d: True


W, KWH, M3 = UnitOfPower.WATT, UnitOfEnergy.KILO_WATT_HOUR, UnitOfVolume.CUBIC_METERS
MEAS, TOT = SensorStateClass.MEASUREMENT, SensorStateClass.TOTAL_INCREASING
has_usage = lambda d: bool(d.get("usage"))  # noqa: E731
has_water = lambda d: bool(d.get("water"))  # noqa: E731
has_sens = lambda d: bool(d.get("sensors"))  # noqa: E731


def _meter(key: str, tk: str, gas: bool = False) -> ToonSensorDesc:
    return ToonSensorDesc(
        key=f"meter_{key}", translation_key=tk, state_class=TOT,
        device_class=SensorDeviceClass.GAS if gas else SensorDeviceClass.ENERGY,
        native_unit_of_measurement=M3 if gas else KWH, suggested_display_precision=3,
        value_fn=lambda d, k=key: (lambda v: round(v / 1000, 3) if v else None)((d.get("meters") or {}).get(k)),
        exists_fn=lambda d, k=key: k in (d.get("meters") or {}),
    )


SENSORS: tuple[ToonSensorDesc, ...] = (
    # thermostaat
    ToonSensorDesc(key="temperature", translation_key="temperature", device_class=SensorDeviceClass.TEMPERATURE,
                   native_unit_of_measurement=UnitOfTemperature.CELSIUS, state_class=MEAS, suggested_display_precision=1,
                   value_fn=lambda d: _n((d.get("therm") or {}).get("currentTemp"), 100)),
    ToonSensorDesc(key="setpoint", translation_key="setpoint", device_class=SensorDeviceClass.TEMPERATURE,
                   native_unit_of_measurement=UnitOfTemperature.CELSIUS, suggested_display_precision=1,
                   value_fn=lambda d: _n((d.get("therm") or {}).get("currentSetpoint"), 100)),
    ToonSensorDesc(key="preset", translation_key="preset", device_class=SensorDeviceClass.ENUM, options=list(PRESET_KEYS.values()),
                   value_fn=lambda d: PRESET_KEYS.get(_n((d.get("therm") or {}).get("activeState")))),
    ToonSensorDesc(key="next_change", translation_key="next_change", device_class=SensorDeviceClass.TIMESTAMP, value_fn=_next_time),
    ToonSensorDesc(key="next_setpoint", translation_key="next_setpoint", device_class=SensorDeviceClass.TEMPERATURE,
                   native_unit_of_measurement=UnitOfTemperature.CELSIUS, suggested_display_precision=1,
                   value_fn=lambda d: _n((d.get("therm") or {}).get("nextSetpoint"), 100) if _next_time(d) else None),
    ToonSensorDesc(key="boiler", translation_key="boiler", device_class=SensorDeviceClass.ENUM, options=list(BOILER.values()),
                   value_fn=lambda d: BOILER.get(_n((d.get("therm") or {}).get("burnerInfo")) or 0)),
    ToonSensorDesc(key="modulation", translation_key="modulation", native_unit_of_measurement=PERCENTAGE, state_class=MEAS,
                   value_fn=lambda d: _n((d.get("therm") or {}).get("currentModulationLevel")),
                   exists_fn=lambda d: "currentModulationLevel" in (d.get("therm") or {})),
    # Toon 2-sensoren
    ToonSensorDesc(key="humidity", translation_key="humidity", device_class=SensorDeviceClass.HUMIDITY,
                   native_unit_of_measurement=PERCENTAGE, state_class=MEAS, suggested_display_precision=0,
                   value_fn=lambda d: (d.get("sensors") or {}).get("humidity"), exists_fn=has_sens),
    ToonSensorDesc(key="eco2", translation_key="eco2", device_class=SensorDeviceClass.CO2,
                   native_unit_of_measurement=CONCENTRATION_PARTS_PER_MILLION, state_class=MEAS,
                   value_fn=lambda d: (d.get("sensors") or {}).get("eco2"), exists_fn=has_sens),
    ToonSensorDesc(key="tvoc", translation_key="tvoc", device_class=SensorDeviceClass.VOLATILE_ORGANIC_COMPOUNDS_PARTS,
                   native_unit_of_measurement=CONCENTRATION_PARTS_PER_BILLION, state_class=MEAS,
                   value_fn=lambda d: (d.get("sensors") or {}).get("tvoc"), exists_fn=has_sens),
    # verbruik nu en vandaag
    ToonSensorDesc(key="power", translation_key="power", device_class=SensorDeviceClass.POWER, native_unit_of_measurement=W,
                   state_class=MEAS, value_fn=lambda d: _u(d, "powerUsage", "value"), exists_fn=has_usage),
    ToonSensorDesc(key="power_avg", translation_key="power_avg", device_class=SensorDeviceClass.POWER, native_unit_of_measurement=W,
                   entity_registry_enabled_default=False, value_fn=lambda d: _u(d, "powerUsage", "avgValue"), exists_fn=has_usage),
    ToonSensorDesc(key="power_production", translation_key="power_production", device_class=SensorDeviceClass.POWER,
                   native_unit_of_measurement=W, state_class=MEAS, value_fn=lambda d: _u(d, "powerProduction", "value"),
                   exists_fn=lambda d: "value" in ((d.get("usage") or {}).get("powerProduction") or {})),
    ToonSensorDesc(key="power_solar", translation_key="power_solar", device_class=SensorDeviceClass.POWER,
                   native_unit_of_measurement=W, state_class=MEAS, value_fn=lambda d: _u(d, "powerUsage", "valueSolar"),
                   exists_fn=lambda d: "valueSolar" in ((d.get("usage") or {}).get("powerUsage") or {})),
    ToonSensorDesc(key="energy_today", translation_key="energy_today", device_class=SensorDeviceClass.ENERGY,
                   native_unit_of_measurement=KWH, state_class=TOT, suggested_display_precision=2, value_fn=_day_elec, exists_fn=has_usage),
    ToonSensorDesc(key="solar_today", translation_key="solar_today", device_class=SensorDeviceClass.ENERGY,
                   native_unit_of_measurement=KWH, state_class=TOT, suggested_display_precision=2,
                   value_fn=lambda d: _u(d, "powerUsage", "solarProducedToday", 1000),
                   exists_fn=lambda d: "solarProducedToday" in ((d.get("usage") or {}).get("powerUsage") or {})),
    ToonSensorDesc(key="gas_today", translation_key="gas_today", device_class=SensorDeviceClass.GAS, native_unit_of_measurement=M3,
                   state_class=TOT, suggested_display_precision=3, value_fn=lambda d: _u(d, "gasUsage", "dayUsage", 1000),
                   exists_fn=lambda d: "dayUsage" in ((d.get("usage") or {}).get("gasUsage") or {})),
    # meterstanden (Energie-dashboard)
    _meter("elec_quantity_lt", "meter_import_low"),
    _meter("elec_quantity_nt", "meter_import_normal"),
    _meter("elec_quantity_lt_produ", "meter_export_low"),
    _meter("elec_quantity_nt_produ", "meter_export_normal"),
    _meter("elec_solar_quantity", "meter_solar"),
    _meter("gas_quantity", "meter_gas", gas=True),
    # water (toonWater)
    ToonSensorDesc(key="water_flow", translation_key="water_flow", device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
                   native_unit_of_measurement=UnitOfVolumeFlowRate.LITERS_PER_MINUTE, state_class=MEAS,
                   value_fn=lambda d: (d.get("water") or {}).get("flow"), exists_fn=has_water),
    ToonSensorDesc(key="water_today", translation_key="water_today", device_class=SensorDeviceClass.WATER,
                   native_unit_of_measurement=UnitOfVolume.LITERS, state_class=TOT,
                   value_fn=lambda d: (d.get("water") or {}).get("today"), exists_fn=has_water),
    ToonSensorDesc(key="water_total", translation_key="water_total", device_class=SensorDeviceClass.WATER,
                   native_unit_of_measurement=M3, state_class=TOT, suggested_display_precision=3,
                   value_fn=lambda d: (lambda v: round(v / 1000, 3) if v else None)((d.get("water") or {}).get("total")),
                   exists_fn=lambda d: bool((d.get("water") or {}).get("total"))),
)


async def async_setup_entry(hass: HomeAssistant, entry: ToonConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    c = entry.runtime_data
    ents: list[SensorEntity] = [ToonSensor(c, d) for d in SENSORS if d.exists_fn(c.data)]
    ents += [ToonPlugPower(c, u) for u in c.data.get("plugs", {})]
    ents += [ToonSmokeBattery(c, u) for u, s in c.data.get("smoke", {}).items() if s.get("battery") not in (None, 255)]
    async_add_entities(ents)


class ToonSensor(ToonEntity, SensorEntity):
    entity_description: ToonSensorDesc

    def __init__(self, coordinator, desc: ToonSensorDesc) -> None:
        super().__init__(coordinator, desc.key)
        self.entity_description = desc

    @property
    def native_value(self):
        return self.entity_description.value_fn(self.coordinator.data)


class ToonPlugPower(ToonEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = W
    _attr_state_class = MEAS
    _attr_translation_key = "plug_power"

    def __init__(self, coordinator, uuid: str) -> None:
        super().__init__(coordinator, f"plug_{uuid}_power")
        self._uuid = uuid
        self._attr_translation_placeholders = {"name": coordinator.data["plugs"][uuid]["name"]}

    @property
    def available(self) -> bool:
        p = self.coordinator.data.get("plugs", {}).get(self._uuid)
        return super().available and bool(p and p["connected"])

    @property
    def native_value(self):
        return (self.coordinator.data.get("plugs", {}).get(self._uuid) or {}).get("watt")


class ToonSmokeBattery(ToonEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = MEAS
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "smoke_battery"

    def __init__(self, coordinator, uuid: str) -> None:
        super().__init__(coordinator, f"smoke_{uuid}_battery")
        self._uuid = uuid
        self._attr_translation_placeholders = {"name": coordinator.data["smoke"][uuid]["name"]}

    @property
    def native_value(self):
        b = (self.coordinator.data.get("smoke", {}).get(self._uuid) or {}).get("battery")
        return None if b is None or b == 255 else max(0, min(100, round(b)))
