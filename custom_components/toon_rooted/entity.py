"""Basis voor alle Toon-entiteiten: één apparaat per Toon."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import ToonCoordinator


class ToonEntity(CoordinatorEntity[ToonCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: ToonCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.unique_id or entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id or entry.entry_id)},
            name=entry.title, manufacturer=MANUFACTURER, model="Toon",
            configuration_url=coordinator.api.base + "/mobile/",
        )

    @property
    def therm(self) -> dict:
        return self.coordinator.data.get("therm") or {}
