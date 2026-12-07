"""Light: the floodlight on outdoor models."""
from __future__ import annotations

from typing import Any

from homeassistant.components.light import ColorMode, LightEntity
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
    async_add_entities(Floodlight(coordinator, did) for did, cam in coordinator.data.items() if cam.has_floodlight)


class Floodlight(WansviewEntity, LightEntity):
    _attr_translation_key = "floodlight"
    _attr_color_mode = ColorMode.ONOFF
    _attr_supported_color_modes = {ColorMode.ONOFF}

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id, "floodlight")

    @property
    def is_on(self) -> bool:
        return bool(self.cam.floodlight_on)

    async def _set(self, on: bool) -> None:
        try:
            await self.coordinator.client.async_set_floodlight(self.cam, on)
        except WansviewError as err:
            raise HomeAssistantError(str(err)) from err
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
