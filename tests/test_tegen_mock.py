"""Laadt de integratie in een echte Home Assistant tegen de nagebootste Toon (mock_ha.py op 127.0.0.1:8170)."""
import os
from datetime import timedelta

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.toon_rooted.const import DOMAIN

PORT = int(os.environ.get("MOCKPORT", "8170"))
LOG = os.environ.get("REQLOG")


def reqs():
    return open(LOG).read().splitlines() if LOG and os.path.exists(LOG) else []


async def _setup(hass):
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["type"] == "form"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_HOST: "127.0.0.1", CONF_PORT: PORT})
    assert r["type"] == "create_entry", r
    await hass.async_block_till_done()
    return r["result"]


async def test_flow_fout(hass):
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_HOST: "127.0.0.1", CONF_PORT: 1})
    assert r["type"] == "form" and r["errors"] == {"base": "cannot_connect"}


async def test_alles(hass):
    hass.config.language = "nl"
    entry = await _setup(hass)
    reg = er.async_get(hass)
    ents = sorted((e.entity_id, e.original_name) for e in reg.entities.values() if e.config_entry_id == entry.entry_id)
    print("\n".join(f"{a}  [{b}]  = {getattr(hass.states.get(a), 'state', '-')}" for a, b in ents))

    cl = [e for e, _ in ents if e.startswith("climate.")][0]
    st = hass.states.get(cl)
    assert st.state == "auto" and st.attributes["current_temperature"] == 20.5 and st.attributes["temperature"] == 21.0
    assert st.attributes["preset_mode"] == "home" and st.attributes["hvac_action"] == "heating"
    assert st.attributes["current_humidity"] == 47.3

    def sid(suffix):
        m = [e for e, _ in ents if e.endswith(suffix)]
        assert m, suffix
        return m[0]

    assert hass.states.get(sid("meterstand_gas")).state not in ("unknown", "unavailable")
    assert float(hass.states.get(sid("meterstand_water")).state) == pytest.approx(1756.271)
    assert hass.states.get(sid("ketel")).state == "heating"
    assert hass.states.get(sid("stand")).state == "home"
    assert hass.states.get(sid("wasmachine")).state == "on"
    assert hass.states.get(sid("vaatwasser")).state == "off"
    assert float(hass.states.get(sid("wasmachine_vermogen")).state) == pytest.approx(412.3)
    assert hass.states.get(sid("temperatuur_thuis")).state == "18.5"

    # temperatuur zetten
    await hass.services.async_call("climate", "set_temperature", {"entity_id": cl, "temperature": 22.5}, blocking=True)
    assert any("roomSetpoint&Setpoint=2250" in r for r in reqs())
    # stand kiezen (programma aan -> state 2 = tijdelijk)
    await hass.services.async_call("climate", "set_preset_mode", {"entity_id": cl, "preset_mode": "sleep"}, blocking=True)
    assert any("changeSchemeState&state=2&temperatureState=2" in r for r in reqs())
    await hass.async_block_till_done()
    # programma uit via schakelaar, daarna stand -> state 0
    await hass.services.async_call("switch", "turn_off", {"entity_id": sid("programma")}, blocking=True)
    assert any(r.endswith("changeSchemeState&state=0") for r in reqs())
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(cl).state == "heat"
    await hass.services.async_call("climate", "set_preset_mode", {"entity_id": cl, "preset_mode": "away"}, blocking=True)
    assert any("changeSchemeState&state=0&temperatureState=3" in r for r in reqs())
    # programma weer aan via hvac_mode
    await hass.services.async_call("climate", "set_hvac_mode", {"entity_id": cl, "hvac_mode": "auto"}, blocking=True)
    assert reqs()[-1].endswith("changeSchemeState&state=1")
    # temperatuur van een stand
    await hass.services.async_call("number", "set_value", {"entity_id": sid("temperatuur_comfort"), "value": 21.5}, blocking=True)
    assert any("setObjectConfig" in r and "2150" in r for r in reqs())
    assert hass.states.get(sid("temperatuur_comfort")).state == "21.5"
    # stekker
    await hass.services.async_call("switch", "turn_on", {"entity_id": sid("vaatwasser")}, blocking=True)
    assert any("basicCommand&uuid=u2&state=1" in r for r in reqs())
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(sid("vaatwasser")).state == "on"
    # vakantie
    end = (dt_util.now() + timedelta(days=3)).replace(tzinfo=None).isoformat(timespec="seconds")
    await hass.services.async_call(DOMAIN, "set_holiday", {"entity_id": cl, "end": end, "temperature": 15}, blocking=True)
    assert any("SetHoliday" in r and "setpoint=1500" in r for r in reqs())
    await hass.services.async_call(DOMAIN, "stop_holiday", {"entity_id": cl}, blocking=True)

    assert await hass.config_entries.async_unload(entry.entry_id)
