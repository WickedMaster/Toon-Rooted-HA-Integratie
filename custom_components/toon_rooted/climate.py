"""Thermostaat: temperatuur, standen (Comfort, Thuis, Slapen, Weg) en programma aan/uit."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.climate import (
    PRESET_AWAY, PRESET_COMFORT, PRESET_HOME, PRESET_SLEEP, ClimateEntity, ClimateEntityFeature, HVACAction, HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, PRECISION_TENTHS, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_platform
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import ToonConfigEntry
from .api import ToonError
from .const import MAX_TEMP, MIN_TEMP, PROG_HOLIDAY, PROG_MANUAL, PROG_MANUALHOLIDAY, STATE_HOLIDAY, TEMP_STEP
from .entity import ToonEntity

PRESET_HOLIDAY = "vacation"
PRESETS = {PRESET_COMFORT: 0, PRESET_HOME: 1, PRESET_SLEEP: 2, PRESET_AWAY: 3}
BY_STATE = {v: k for k, v in PRESETS.items()} | {4: PRESET_HOLIDAY}


async def async_setup_entry(hass: HomeAssistant, entry: ToonConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([ToonClimate(entry.runtime_data)])
    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service("set_holiday", {
        vol.Required("end"): cv.datetime,
        vol.Required("temperature"): vol.All(vol.Coerce(float), vol.Range(min=MIN_TEMP, max=MAX_TEMP)),
        vol.Optional("start"): cv.datetime,
    }, "async_set_holiday")
    platform.async_register_entity_service("stop_holiday", {}, "async_stop_holiday")


def _c(v: Any) -> float | None:
    try:
        return int(v) / 100
    except (TypeError, ValueError):
        return None


class ToonClimate(ToonEntity, ClimateEntity):
    _attr_name = None
    _attr_translation_key = "thermostat"
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = TEMP_STEP
    _attr_precision = PRECISION_TENTHS
    _attr_min_temp = MIN_TEMP
    _attr_max_temp = MAX_TEMP
    _attr_hvac_modes = [HVACMode.HEAT, HVACMode.AUTO]
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.PRESET_MODE

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "climate")

    @property
    def current_temperature(self) -> float | None:
        return _c(self.therm.get("currentTemp"))

    @property
    def target_temperature(self) -> float | None:
        return _c(self.therm.get("currentSetpoint"))

    @property
    def current_humidity(self) -> float | None:
        s = self.coordinator.data.get("sensors")
        return s["humidity"] if s else None

    @property
    def hvac_mode(self) -> HVACMode:
        return HVACMode.HEAT if int(self.therm.get("programState") or 0) == PROG_MANUAL else HVACMode.AUTO

    @property
    def hvac_action(self) -> HVACAction:
        return HVACAction.HEATING if int(self.therm.get("burnerInfo") or 0) in (1, 3) else HVACAction.IDLE

    @property
    def preset_modes(self) -> list[str]:
        p = list(PRESETS)
        if self.preset_mode == PRESET_HOLIDAY:
            p.append(PRESET_HOLIDAY)
        return p

    @property
    def preset_mode(self) -> str | None:
        try:
            st = int(self.therm.get("activeState"))
        except (TypeError, ValueError):
            return None
        if int(self.therm.get("programState") or 0) in (PROG_HOLIDAY, PROG_MANUALHOLIDAY):
            st = STATE_HOLIDAY
        return BY_STATE.get(st)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        t = self.therm
        a: dict[str, Any] = {"program_state": t.get("programState")}
        try:
            nt = int(t.get("nextTime") or 0)
        except (TypeError, ValueError):
            nt = 0
        if nt > 0 and int(t.get("programState") or 0) != PROG_MANUAL:
            a["next_change"] = dt_util.utc_from_timestamp(nt).isoformat()
            a["next_preset"] = BY_STATE.get(int(t.get("nextState") or -1))
            a["next_setpoint"] = _c(t.get("nextSetpoint"))
        return a

    async def _run(self, coro) -> None:
        try:
            await coro
        except ToonError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_request_refresh()

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if (t := kwargs.get(ATTR_TEMPERATURE)) is not None:
            await self._run(self.coordinator.api.set_setpoint(float(t)))

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        await self._run(self.coordinator.api.change_scheme(0 if hvac_mode == HVACMode.HEAT else 1))

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if preset_mode not in PRESETS:
            raise ServiceValidationError("Een vakantie zet je met de actie toon_rooted.set_holiday")
        # zelfde als de app: zonder programma blijft het programma uit, met programma tot het volgende programmablok
        manual = int(self.therm.get("programState") or 0) == PROG_MANUAL
        await self._run(self.coordinator.api.change_scheme(0 if manual else 2, PRESETS[preset_mode]))

    async def async_set_holiday(self, end, temperature: float, start=None) -> None:
        e, s = dt_util.as_utc(dt_util.as_local(end) if end.tzinfo is None else end), None
        if start is not None:
            s = int(dt_util.as_utc(dt_util.as_local(start) if start.tzinfo is None else start).timestamp())
        if e.timestamp() <= (s or dt_util.utcnow().timestamp()):
            raise ServiceValidationError("Het einde van de vakantie moet na het begin liggen")
        await self._run(self.coordinator.api.set_holiday(int(e.timestamp()), temperature, s))

    async def async_stop_holiday(self) -> None:
        await self._run(self.coordinator.api.stop_holiday(self.target_temperature or 18.0))
