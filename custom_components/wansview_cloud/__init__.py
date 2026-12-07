"""Wansview Cloud: Wansview / AJCloud cameras in Home Assistant."""
from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import WansviewAuthError, WansviewCamera, WansviewClient, WansviewError
from .const import CONF_APP, DEFAULT_APP, DOMAIN, SCAN_INTERVAL_SECONDS

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.CAMERA, Platform.LIGHT, Platform.SENSOR, Platform.SWITCH]


class WansviewCoordinator(DataUpdateCoordinator[dict[str, WansviewCamera]]):
    """Polls the cloud for camera details."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: WansviewClient) -> None:
        super().__init__(
            hass, _LOGGER, name=DOMAIN, config_entry=entry,
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, WansviewCamera]:
        try:
            return await self.client.async_cameras()
        except WansviewAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except WansviewError as err:
            raise UpdateFailed(str(err)) from err


type WansviewConfigEntry = ConfigEntry[WansviewCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: WansviewConfigEntry) -> bool:
    client = WansviewClient(
        async_get_clientsession(hass),
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
        entry.data.get(CONF_APP, DEFAULT_APP),
    )
    coordinator = WansviewCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WansviewConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
