"""Wansview Cloud: Wansview / AJCloud cameras in Home Assistant."""
from __future__ import annotations

from datetime import timedelta
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import WansviewAuthError, WansviewCamera, WansviewClient, WansviewError
from .const import (
    CONF_APP,
    DEFAULT_APP,
    DOMAIN,
    EVENT_MOTION,
    EVENT_SCAN_SECONDS,
    MOTION_HOLD_SECONDS,
    SCAN_INTERVAL_SECONDS,
)

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.CAMERA,
    Platform.EVENT,
    Platform.IMAGE,
    Platform.LIGHT,
    Platform.SENSOR,
    Platform.SWITCH,
]


def _first_url(items: Any) -> str | None:
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict) and item.get("url"):
                return str(item["url"])
    return None


def summarize_alarm(alarm: dict[str, Any]) -> dict[str, Any]:
    """The useful parts of one cloud motion event."""
    media = {"original", "thumbnail", "video", "voice", "audio", "image"}
    tags = sorted(t for t in 
        {str(i.get("tags")) for i in (alarm.get("images") or []) + (alarm.get("avs") or []) if isinstance(i, dict) and i.get("tags")}
        | {t for t in str(alarm.get("type") or alarm.get("aiType") or alarm.get("cognitive") or "").split(",") if t}
        if t not in media
    )
    return {
        "cts": int(alarm.get("cts") or 0),
        "camera_time": alarm.get("ctime"),
        "duration_ms": int(alarm.get("dur") or 0),
        "image_url": _first_url(alarm.get("images")),
        "video_url": _first_url(alarm.get("avs")),
        "tags": tags,
        # Any other plain fields the cloud sends (event type codes and the like).
        "details": {
            k: v for k, v in alarm.items()
            if k not in {"did", "cts", "ctime", "cdate", "dur", "images", "avs"} and not isinstance(v, (dict, list))
        },
    }


class WansviewCoordinator(DataUpdateCoordinator[dict[str, WansviewCamera]]):
    """Polls the cloud for camera details."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: WansviewClient) -> None:
        super().__init__(
            hass, _LOGGER, name=DOMAIN, config_entry=entry,
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )
        self.client = client
        self.events: WansviewEventCoordinator | None = None

    async def _async_update_data(self) -> dict[str, WansviewCamera]:
        try:
            return await self.client.async_cameras()
        except WansviewAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except WansviewError as err:
            raise UpdateFailed(str(err)) from err


class WansviewEventCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Polls each camera's motion-event list and fires an HA event for new ones."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, main: WansviewCoordinator) -> None:
        super().__init__(
            hass, _LOGGER, name=f"{DOMAIN}_events", config_entry=entry,
            update_interval=timedelta(seconds=EVENT_SCAN_SECONDS),
        )
        self.main = main
        self._last_cts: dict[str, int] = {}
        self.motion_until: dict[str, float] = {}

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        latest: dict[str, dict[str, Any]] = dict(self.data or {})
        for did, cam in (self.main.data or {}).items():
            try:
                alarms = await self.main.client.async_alarms(cam)
            except WansviewAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except WansviewError as err:
                _LOGGER.debug("Events for %s unavailable: %s", cam.name, err)
                continue
            events = sorted((summarize_alarm(a) for a in alarms), key=lambda e: e["cts"])
            if not events:
                continue
            first_run = did not in self._last_cts
            last = self._last_cts.get(did, 0)
            fresh = [] if first_run else [e for e in events if e["cts"] > last]
            self._last_cts[did] = max(last, events[-1]["cts"])
            latest[did] = {**events[-1], "new": bool(fresh)}
            for ev in fresh:
                self.motion_until[did] = time.monotonic() + MOTION_HOLD_SECONDS
                self.hass.bus.async_fire(EVENT_MOTION, {"device_id": did, "camera": cam.name, **ev})
        return latest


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
    coordinator.events = WansviewEventCoordinator(hass, entry, coordinator)
    await coordinator.events.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WansviewConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
