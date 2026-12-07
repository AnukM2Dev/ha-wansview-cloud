"""Binary sensor: is the camera connected to the cloud."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

import time

from homeassistant.core import callback
from homeassistant.helpers.event import async_call_later

from . import WansviewConfigEntry
from .const import MOTION_HOLD_SECONDS
from .entity import WansviewEntity
from .events_base import WansviewEventEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: WansviewConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = [OnlineSensor(coordinator, did) for did in coordinator.data]
    entities += [MotionSensor(coordinator, did) for did, cam in coordinator.data.items() if cam.emc]
    async_add_entities(entities)


class OnlineSensor(WansviewEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id, "online")

    @property
    def is_on(self) -> bool:
        return self.cam.online


class MotionSensor(WansviewEventEntity, BinarySensorEntity):
    """On for a short while after each new cloud motion event (usable by Alarmo)."""

    _attr_device_class = BinarySensorDeviceClass.MOTION

    def __init__(self, main, device_id: str) -> None:
        super().__init__(main, device_id, "motion")
        self._off_timer = None

    @property
    def is_on(self) -> bool:
        return time.monotonic() < self.coordinator.motion_until.get(self._device_id, 0)

    @property
    def extra_state_attributes(self):
        ev = self.latest or {}
        return {"last_event_tags": ev.get("tags"), "last_event_camera_time": ev.get("camera_time")}

    @callback
    def _handle_coordinator_update(self) -> None:
        if self._off_timer:
            self._off_timer()
            self._off_timer = None
        if self.is_on:
            self._off_timer = async_call_later(self.hass, MOTION_HOLD_SECONDS + 1, self._expire)
        super()._handle_coordinator_update()

    @callback
    def _expire(self, _now) -> None:
        self._off_timer = None
        self.async_write_ha_state()

    async def async_will_remove_from_hass(self) -> None:
        if self._off_timer:
            self._off_timer()
