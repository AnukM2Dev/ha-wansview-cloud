"""Image: the picture from the camera's latest motion event."""
from __future__ import annotations

from datetime import UTC, datetime

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WansviewConfigEntry
from .events_base import WansviewEventEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: WansviewConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    main = entry.runtime_data
    async_add_entities(LastMotionImage(hass, main, did) for did, cam in main.data.items() if cam.emc)


class LastMotionImage(WansviewEventEntity, ImageEntity):
    _attr_translation_key = "last_motion"

    def __init__(self, hass: HomeAssistant, main, device_id: str) -> None:
        WansviewEventEntity.__init__(self, main, device_id, "last_motion")
        ImageEntity.__init__(self, hass)
        self._apply()

    def _apply(self) -> None:
        ev = self.latest or {}
        url = ev.get("image_url")
        if url and url != self._attr_image_url:
            self._attr_image_url = url
            self._cached_image = None
            cts = ev.get("cts") or 0
            self._attr_image_last_updated = datetime.fromtimestamp(cts / 1000, UTC) if cts else datetime.now(UTC)

    @callback
    def _handle_coordinator_update(self) -> None:
        self._apply()
        super()._handle_coordinator_update()

    @property
    def extra_state_attributes(self):
        ev = self.latest or {}
        return {"video_url": ev.get("video_url"), "tags": ev.get("tags"), "camera_time": ev.get("camera_time")}
