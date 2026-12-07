"""Base for entities fed by the motion-event coordinator."""
from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import WansviewCoordinator, WansviewEventCoordinator
from .const import DOMAIN, MANUFACTURER


class WansviewEventEntity(CoordinatorEntity[WansviewEventCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, main: WansviewCoordinator, device_id: str, key: str) -> None:
        assert main.events is not None
        super().__init__(main.events)
        self._device_id = device_id
        self._attr_unique_id = f"{device_id}_{key}"
        cam = main.data[device_id]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)}, name=cam.name, manufacturer=MANUFACTURER, model=cam.model
        )

    @property
    def latest(self) -> dict[str, Any] | None:
        return (self.coordinator.data or {}).get(self._device_id)
