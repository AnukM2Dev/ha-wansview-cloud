"""Event: fires once for each new motion event the camera uploads to the cloud."""
from __future__ import annotations

from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WansviewConfigEntry
from .events_base import WansviewEventEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: WansviewConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    main = entry.runtime_data
    async_add_entities(MotionEvent(main, did) for did, cam in main.data.items() if cam.emc)


class MotionEvent(WansviewEventEntity, EventEntity):
    _attr_translation_key = "motion_event"
    _attr_device_class = EventDeviceClass.MOTION
    _attr_event_types = ["motion"]

    def __init__(self, main, device_id: str) -> None:
        super().__init__(main, device_id, "motion_event")
        self._fired_cts = 0

    @callback
    def _handle_coordinator_update(self) -> None:
        ev = self.latest
        if ev and ev.get("new") and ev["cts"] > self._fired_cts:
            self._fired_cts = ev["cts"]
            self._trigger_event("motion", {k: v for k, v in ev.items() if k != "new"})
        super()._handle_coordinator_update()
