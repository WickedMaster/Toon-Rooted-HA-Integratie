"""Rechtstreekse verbinding met de geroote Toon in het thuisnetwerk (zonder Eneco)."""
from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any
from urllib.parse import quote
from xml.sax.saxutils import escape

import aiohttp

from .const import RRD_METERS

STATES_URL = "/hcb_config?action=getObjectConfigTree&package=happ_thermstat&internalAddress=thermostatStates"


class ToonError(Exception):
    """De Toon gaf geen bruikbaar antwoord."""


def _first(v: Any) -> Any:
    return v[0] if isinstance(v, list) and v else v


def _num(v: Any) -> float | None:
    v = _first(v)
    if v is None or v == "":
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if n == n else None  # NaN eruit


def _xml(k: str, v: Any) -> str:
    if isinstance(v, list):
        return "".join(_xml(k, i) for i in v)
    if isinstance(v, dict):
        return f"<{k}>" + "".join(_xml(a, b) for a, b in v.items()) + f"</{k}>"
    return f"<{k}>{escape(str(v))}</{k}>"


class ToonApi:
    """Kleine client voor de http-opvragen van de Toon (dezelfde als het Toon-scherm en de app gebruiken)."""

    def __init__(self, session: aiohttp.ClientSession, host: str, port: int = 80) -> None:
        self._s = session
        self.base = f"http://{host}:{port}" if port != 80 else f"http://{host}"

    async def _get(self, path: str, timeout: float = 10, allow_404: bool = False) -> Any:
        try:
            async with self._s.get(self.base + path, timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                if allow_404 and r.status == 404:
                    return None
                if r.status != 200:
                    raise ToonError(f"HTTP {r.status} op {path.split('?')[0]}")
                text = await r.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise ToonError(f"Geen verbinding met de Toon ({err.__class__.__name__})") from err
        try:
            return json.loads(text)
        except ValueError as err:
            if allow_404:
                return None
            raise ToonError(f"Geen geldige JSON van {path.split('?')[0]}") from err

    # ---------- lezen ----------
    async def thermostat(self) -> dict:
        d = await self._get("/happ_thermstat?action=getThermostatInfo")
        if not isinstance(d, dict) or d.get("result") != "ok":
            raise ToonError("Thermostaat gaf geen geldig antwoord")
        return d

    async def usage(self) -> dict | None:
        try:
            d = await self._get("/happ_pwrusage?action=GetCurrentUsage")
        except ToonError:
            return None
        return d if isinstance(d, dict) and d.get("result") == "ok" else None

    async def water(self) -> dict | None:
        """toonWater-app: {"result":"ok","water":{flow l/min, total l, value l vandaag, avgValue l/dag}}"""
        try:
            d = await self._get("/water.html", allow_404=True)
        except ToonError:
            return None
        if isinstance(d, dict) and d.get("result") == "ok" and isinstance(d.get("water"), dict):
            w = d["water"]
            return {"flow": _num(w.get("flow")), "total": _num(w.get("total")), "today": _num(w.get("value")), "avg": _num(w.get("avgValue"))}
        return None

    async def sensors(self) -> dict | None:
        """Toon 2: luchtvochtigheid, eCO2, TVOC (een Toon 1 heeft geen sensoren)."""
        try:
            d = await self._get("/tsc/sensors", allow_404=True)
        except ToonError:
            return None
        if not isinstance(d, dict):
            return None
        h = _num(d.get("humidity"))
        if h is None or not 0 < h <= 100:
            return None
        return {"humidity": h, "eco2": _num(d.get("eco2")), "tvoc": _num(d.get("tvoc"))}

    async def states(self) -> dict[int, float]:
        d = await self._get(STATES_URL)
        out: dict[int, float] = {}
        for s in (((d or {}).get("states") or [{}])[0].get("state") or []):
            try:
                i, t = int(_first(s.get("id"))), int(_first(s.get("tempValue")))
            except (TypeError, ValueError):
                continue
            if 0 <= i <= 3 and t > 0:
                out[i] = t / 100
        return out

    async def meter(self, logger: str) -> float | None:
        """Laatste tellerstand uit de Toon (Wh of liters)."""
        now = int(time.time())
        path = (f"/hcb_rrd?action=getRrdData&loggerName={logger}&rra=5yrhours&readableTime=0&nullForNaN=1"
                f"&from={now - 6 * 3600}&to={now}")
        try:
            d = await self._get(path, timeout=15)
        except ToonError:
            return None
        if not isinstance(d, dict):
            return None
        last = None
        for k in sorted(d, key=lambda x: int(x) if str(x).isdigit() else 0):
            v = _num(d[k])
            if v is not None and v > 0:
                last = v
        return last

    async def meters(self) -> dict[str, float]:
        res = await asyncio.gather(*(self.meter(m) for m in RRD_METERS))
        return {m: v for m, v in zip(RRD_METERS, res) if v is not None}

    async def zwave(self) -> dict:
        try:
            d = await self._get("/hdrv_zwave?action=getDevices.json")
        except ToonError:
            return {}
        return d if isinstance(d, dict) else {}

    async def holidays(self) -> list[dict]:
        d = await self._get("/happ_thermstat?action=GetHolidays")
        return d.get("entry") or [] if isinstance(d, dict) and d.get("result") == "ok" else []

    # ---------- schrijven ----------
    async def _ok(self, path: str) -> None:
        d = await self._get(path)
        if isinstance(d, dict) and d.get("result") not in (None, "ok"):
            raise ToonError(f"De Toon weigerde de opdracht ({d.get('result')})")

    async def set_setpoint(self, temp: float) -> None:
        await self._ok(f"/happ_thermstat?action=roomSetpoint&Setpoint={int(round(temp * 100))}")

    async def change_scheme(self, state: int, temp_state: int | None = None) -> None:
        q = f"&state={state}" + (f"&temperatureState={temp_state}" if temp_state is not None else "")
        await self._ok("/happ_thermstat?action=changeSchemeState" + q)

    async def set_state_temps(self, temps: dict[int, float]) -> None:
        """Temperatuur van standen wijzigen (thermostatStates in hcb_config), net als de app; daarna teruglezen."""
        d = await self._get(STATES_URL)
        lst = (((d or {}).get("states") or [{}])[0].get("state")) or []
        if not lst:
            raise ToonError("Kon de standen niet lezen")
        want = {i: int(round(t * 100)) for i, t in temps.items()}
        for s in lst:
            try:
                i = int(_first(s.get("id")))
            except (TypeError, ValueError):
                continue
            if i in want:
                s["tempValue"] = [str(want[i])]
        xml = "<Config><device>" + "".join(_xml(k, v) for k, v in d.items() if k != "result") + "</device></Config>"
        await self._ok("/hcb_config?action=setObjectConfig&config=" + quote(xml, safe=""))
        for _ in range(6):
            got = await self.states()
            if all(abs(got.get(i, -1) * 100 - v) < 1 for i, v in want.items()):
                return
            await asyncio.sleep(1)
        raise ToonError("De Toon heeft de nieuwe temperatuur niet overgenomen")

    async def plug(self, uuid: str, on: bool) -> None:
        await self._get(f"/hdrv_zwave?action=basicCommand&uuid={quote(uuid)}&state={1 if on else 0}")
        await self._get(f"/hdrv_zwave?action=GetBasic&waitForReponse=0&timeout=120&&uuid={quote(uuid)}")

    async def set_holiday(self, end_ts: int, temp: float, start_ts: int | None = None) -> None:
        start = start_ts or int(time.time())
        await self._ok(f"/happ_thermstat?action=SetHoliday&startTimeT={start}&endTimeT={int(end_ts)}&setpoint={int(round(temp * 100))}")

    async def stop_holiday(self, current_setpoint: float) -> None:
        now = int(time.time())
        for e in await self.holidays():
            eid, st, en = str(_first(e.get("entryId"))), int(_first(e.get("startTimeT")) or 0), int(_first(e.get("endTimeT")) or 0)
            if en <= now:
                continue
            if st <= now:
                await self._ok(f"/happ_thermstat?action=SetHoliday&entryId={quote(eid)}&startTimeT={st}&endTimeT={now + 3}"
                               f"&setpoint={int(round(current_setpoint * 100))}")
            else:
                await self._ok(f"/happ_thermstat?action=RemoveHoliday&entryId={quote(eid)}")


PLUG_TYPES = {"FGWPF102", "ZMNHYD1", "FGWP011", "NAS_WR01Z", "NAS_WR01ZE", "NAS_WR02ZE", "EMPOWER", "EM6550_v1"}


def parse_zwave(d: dict) -> tuple[dict[str, dict], dict[str, dict]]:
    """Slimme stekkers en rookmelders uit getDevices.json, met dezelfde regels als de app."""
    plugs: dict[str, dict] = {}
    smoke: dict[str, dict] = {}
    for k, x in (d or {}).items():
        if k == "dev_settings_device" or not isinstance(x, dict) or not x.get("uuid"):
            continue
        typ, name = str(x.get("type") or ""), str(x.get("name") or "")
        cc = str(x.get("supportedCC") or x.get("ccList") or "").lower().split()
        is_smoke = bool(re.search(r"FGSD|smoke|rook", f"{typ} {name}", re.I)) or (
            "71" in cc and "80" in cc and "25" not in cc and "26" not in cc)
        uuid = str(x["uuid"])
        if is_smoke:
            batt = None
            for key, v in x.items():
                if key.lower().startswith("batt"):
                    batt = _num(v)
                    break
            smoke[uuid] = {"name": name or "Rookmelder", "connected": str(x.get("IsConnected")) == "1", "battery": batt}
            continue
        if typ.upper().startswith("HAE_METER") or name.upper().startswith("HAE_METER"):
            continue
        if cc:
            is_plug = "25" in cc or "26" in cc
        else:
            is_plug = typ in PLUG_TYPES or ("CurrentElectricityFlow" in x and ("TargetStatus" in x or "CurrentState" in x))
        if not is_plug:
            continue
        watt = _num(x.get("CurrentElectricityFlow"))
        unknown = str(x.get("TargetStatus")) == "-1" and str(x.get("CurrentState", "-1")) == "-1" and watt is None
        plugs[uuid] = {"name": name or typ or "Stekker", "connected": str(x.get("IsConnected")) == "1" and not unknown,
                       "on": str(x.get("TargetStatus")) == "1" or str(x.get("CurrentState")) == "1", "watt": watt}
    return plugs, smoke
