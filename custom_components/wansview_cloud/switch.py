"""Switch: the camera's own local RTSP server (hidden in the Wansview app on some models)."""
from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WansviewConfigEntry
from .api import WansviewError
from .entity import WansviewEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: WansviewConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    # Offer the switch unless the camera explicitly says it has no RTSP server.
    entities: list[SwitchEntity] = [
        RtspSwitch(coordinator, did) for did, cam in coordinator.data.items() if cam.rtsp_supported is not False
    ]
    entities += [SirenSwitch(coordinator, did) for did, cam in coordinator.data.items() if cam.has_siren]
    async_add_entities(entities)


class RtspSwitch(WansviewEntity, SwitchEntity):
    _attr_translation_key = "local_rtsp"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:cctv"

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id, "local_rtsp")

    @property
    def is_on(self) -> bool:
        return self.cam.rtsp_enabled

    async def _set(self, on: bool) -> None:
        try:
            await self.coordinator.client.async_set_rtsp(self.cam, on)
        except WansviewError as err:
            raise HomeAssistantError(str(err)) from err
        await asyncio.sleep(3)
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)


class SirenSwitch(WansviewEntity, SwitchEntity):
    _attr_translation_key = "siren"
    _attr_icon = "mdi:alarm-light"

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id, "siren")

    @property
    def is_on(self) -> bool:
        return bool(self.cam.siren_on)

    async def _set(self, on: bool) -> None:
        try:
            await self.coordinator.client.async_set_siren(self.cam, on)
        except WansviewError as err:
            raise HomeAssistantError(str(err)) from err
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
