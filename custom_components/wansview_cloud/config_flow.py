"""Config flow: sign in with the Wansview app account."""
from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import WansviewAuthError, WansviewClient, WansviewError
from .const import APP_PROFILES, CONF_APP, DEFAULT_APP, DOMAIN

_LOGGER = logging.getLogger(__name__)


class WansviewConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _try(self, data: dict[str, Any]) -> tuple[str | None, int]:
        client = WansviewClient(
            async_get_clientsession(self.hass), data[CONF_USERNAME], data[CONF_PASSWORD], data.get(CONF_APP, DEFAULT_APP)
        )
        try:
            cams = await client.async_cameras()
        except WansviewAuthError as err:
            _LOGGER.debug("Sign-in failed: %s", err)
            return "invalid_auth", 0
        except WansviewError as err:
            _LOGGER.debug("Cloud error: %s", err)
            return "cannot_connect", 0
        return None, len(cams)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_USERNAME].strip().lower())
            self._abort_if_unique_id_configured()
            error, count = await self._try(user_input)
            if error:
                errors["base"] = error
            elif count == 0:
                errors["base"] = "no_cameras"
            else:
                return self.async_create_entry(title=f"Wansview ({user_input[CONF_USERNAME]})", data=user_input)
        schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Required(CONF_APP, default=DEFAULT_APP): vol.In(list(APP_PROFILES)),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            data = {**entry.data, CONF_PASSWORD: user_input[CONF_PASSWORD]}
            error, _ = await self._try(data)
            if not error:
                return self.async_update_reload_and_abort(entry, data=data)
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}), errors=errors
        )
