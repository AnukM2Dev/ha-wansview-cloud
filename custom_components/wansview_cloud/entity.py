"""Shared base entity."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import WansviewCoordinator
from .api import WansviewCamera
from .const import DOMAIN, MANUFACTURER


class WansviewEntity(CoordinatorEntity[WansviewCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: WansviewCoordinator, device_id: str, key: str) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._attr_unique_id = f"{device_id}_{key}"
        cam = self.cam
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name=cam.name,
            manufacturer=MANUFACTURER,
            model=cam.model,
            sw_version=cam.firmware,
        )

    @property
    def cam(self) -> WansviewCamera:
        return self.coordinator.data[self._device_id]

    @property
    def available(self) -> bool:
        return super().available and self._device_id in self.coordinator.data
