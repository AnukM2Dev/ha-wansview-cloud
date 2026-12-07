"""Diagnostics download, with secrets removed."""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from . import WansviewConfigEntry

REDACT = {
    CONF_PASSWORD, CONF_USERNAME, "password", "username", "accessToken", "token", "signToken",
    "snapshotUrl", "localAccountConfig", "wifiSsid", "ssid", "mac", "macAddr", "email", "uid",
    "localUrl", "url", "deviceKey", "secret", "p2pKey",
}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: WansviewConfigEntry) -> dict[str, Any]:
    cams = entry.runtime_data.data
    return {
        "cameras": {
            did: async_redact_data({"listing": cam.listing, "info": cam.info, "gateway": cam.gateway}, REDACT)
            for did, cam in cams.items()
        }
    }
