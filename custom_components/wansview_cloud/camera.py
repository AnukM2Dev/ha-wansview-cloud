"""Camera: local RTSP stream when the camera's RTSP server is on, cloud snapshot otherwise."""
from __future__ import annotations

from typing import Any

from homeassistant.components.camera import Camera, CameraEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WansviewConfigEntry
from .entity import WansviewEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: WansviewConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(WansviewCameraEntity(coordinator, did) for did in coordinator.data)


class WansviewCameraEntity(WansviewEntity, Camera):
    _attr_name = None

    def __init__(self, coordinator, device_id: str) -> None:
        WansviewEntity.__init__(self, coordinator, device_id, "camera")
        Camera.__init__(self)
        self._last_image: bytes | None = None

    @property
    def supported_features(self) -> CameraEntityFeature:
        return CameraEntityFeature.STREAM if self.cam.rtsp_url() else CameraEntityFeature(0)

    @property
    def is_streaming(self) -> bool:
        return bool(self.cam.rtsp_url())

    async def stream_source(self) -> str | None:
        return self.cam.rtsp_url()

    async def async_camera_image(self, width: int | None = None, height: int | None = None) -> bytes | None:
        url = self.cam.snapshot_url
        if url:
            img = await self.coordinator.client.async_fetch_image(url)
            if img:
                self._last_image = img
        return self._last_image

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        cam = self.cam
        return {
            "model": cam.model,
            "local_ip": cam.local_ip,
            "battery_model": cam.is_battery_model,
            "cloud_status": cam.status_raw,
            "power_info": cam.power_info,
            "rtsp_supported": cam.rtsp_supported,
            "rtsp_enabled": cam.rtsp_enabled,
            "rtsp_port": cam.rtsp_port,
            "rtsp_requires_login": cam.rtsp_requires_login,
            # Credential-free URL, safe to show; the stream itself uses the full one.
            "rtsp_url": cam.rtsp_url(include_credentials=False),
            "capability": cam.capability,
            "info_sections": sorted(cam.info),
        }
