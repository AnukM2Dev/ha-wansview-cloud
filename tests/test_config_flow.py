from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType

from custom_components.wansview_cloud.api import WansviewAuthError, WansviewCamera
from custom_components.wansview_cloud.const import DOMAIN


async def test_flow_ok_and_bad_password(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    with patch(
        "custom_components.wansview_cloud.config_flow.WansviewClient.async_cameras", side_effect=WansviewAuthError("no")
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"username": "a@b.c", "password": "bad", "app": "wansview"}
        )
    assert result["errors"] == {"base": "invalid_auth"}
    with patch(
        "custom_components.wansview_cloud.config_flow.WansviewClient.async_cameras",
        return_value={"X": WansviewCamera("X", {})},
    ), patch("custom_components.wansview_cloud.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"username": "a@b.c", "password": "good", "app": "wansview"}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
