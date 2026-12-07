"""Set the integration up against a fake cloud and check the entities."""
from unittest.mock import AsyncMock, patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.wansview_cloud.api import WansviewCamera
from custom_components.wansview_cloud.const import DOMAIN


def _cams(rtsp_on: bool = False):
    return {
        "OUT1": WansviewCamera(
            "OUT1",
            {"aliasName": "Driveway"},
            {
                "base": {"prodName": "W8", "fwVersion": "1.2.3", "onlineStatus": 2},
                "networkConfig": {"localIp": "10.77.0.43", "wifiSignal": "71"},
                "rtspConfig": {"enable": "1" if rtsp_on else "0", "port": "554", "verify": "0"},
                "capability": {"localRtsp": "1"},
            },
        ),
        "BAT1": WansviewCamera(
            "BAT1",
            {"aliasName": "Barn"},
            {
                "base": {"prodName": "A1", "onlineStatus": 1, "battery": 88},
                "capability": {"localRtsp": "0", "battery": "1", "floodlight": "1", "siren": "1"},
                # Battery models report a default rtspConfig with no server behind it.
                "rtspConfig": {"enable": "1", "port": "554", "verify": "1"},
                "networkConfig": {"localIp": "10.77.0.199"},
                "floodlightConfig": {"toggle": "off", "brightness": "2"},
                "sirenConfig": {"toggle": "off"},
            },
        ),
    }


async def test_setup_and_rtsp_switch(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={"username": "a@b.c", "password": "x", "app": "wansview"})
    entry.add_to_hass(hass)
    state = {"on": False}

    async def cams():
        return _cams(state["on"])

    async def set_rtsp(cam, on):
        state["on"] = on

    with patch("custom_components.wansview_cloud.WansviewClient.async_cameras", side_effect=cams), patch(
        "custom_components.wansview_cloud.WansviewClient.async_alarms", return_value=[]
    ), patch(
        "custom_components.wansview_cloud.WansviewClient.async_set_rtsp", side_effect=set_rtsp
    ), patch("custom_components.wansview_cloud.switch.asyncio.sleep", new=AsyncMock()), patch(
        "custom_components.wansview_cloud.WansviewClient.async_set_floodlight", new=AsyncMock()
    ) as flood:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        cam = hass.states.get("camera.driveway")
        assert cam is not None, sorted(hass.states.async_entity_ids())
        assert cam.attributes["rtsp_supported"] is True
        assert cam.attributes["rtsp_url"] is None
        assert hass.states.get("binary_sensor.driveway_connectivity").state == "on"
        assert hass.states.get("binary_sensor.barn_connectivity").state == "off"
        assert hass.states.get("sensor.driveway_wi_fi_signal").state == "71"
        assert hass.states.get("sensor.barn_battery").state == "88"
        # Battery camera says it has no RTSP server: no switch for it.
        assert hass.states.get("switch.barn_local_rtsp_stream") is None

        sw = hass.states.get("switch.driveway_local_rtsp_stream")
        assert sw.state == "off"
        await hass.services.async_call("switch", "turn_on", {"entity_id": sw.entity_id}, blocking=True)
        await hass.async_block_till_done()
        assert hass.states.get("switch.driveway_local_rtsp_stream").state == "on"
        cam = hass.states.get("camera.driveway")
        assert cam.attributes["rtsp_url"] == "rtsp://10.77.0.43:554/live/ch0"
        barn = hass.states.get("camera.barn")
        assert barn.attributes["rtsp_url"] is None and barn.attributes["battery_model"] is True
        assert hass.states.get("light.barn_floodlight").state == "off"
        assert hass.states.get("switch.barn_siren").state == "off"
        assert hass.states.get("light.driveway_floodlight") is None
        await hass.services.async_call("light", "turn_on", {"entity_id": "light.barn_floodlight"}, blocking=True)
        assert flood.await_args.args[1] is True
        assert await hass.config_entries.async_unload(entry.entry_id)
