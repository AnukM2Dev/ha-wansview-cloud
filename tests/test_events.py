"""Motion events from the cloud become an event, a motion sensor and an image."""
from unittest.mock import patch

from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from custom_components.wansview_cloud.api import WansviewCamera
from custom_components.wansview_cloud.const import DOMAIN, EVENT_MOTION


def _cams():
    cam = WansviewCamera(
        "OUT1", {"aliasName": "Driveway"},
        {"base": {"prodName": "A1", "onlineStatus": 2}, "capability": {"localRtsp": "0", "battery": "1"}},
    )
    cam.emc = "https://emc-us.ajcloud.net/api"
    return {"OUT1": cam}


def _alarm(cts):
    return {
        "did": "OUT1", "cts": str(cts), "ctime": "20261207081500", "dur": "10000",
        "images": [{"tags": "original", "url": f"https://img/{cts}.jpg"}],
        "avs": [{"tags": "video", "url": f"https://vid/{cts}.ts"}],
    }


async def test_new_motion_event(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={"username": "a@b.c", "password": "x", "app": "wansview"})
    entry.add_to_hass(hass)
    alarms = [_alarm(1000)]
    fired = async_capture_events(hass, EVENT_MOTION)

    async def fake_post(url, data, device_id=None, **kw):
        assert url.endswith("/v1/alarms-survey")
        return {"code": 0, "result": {"alarms": list(alarms)}}

    with patch("custom_components.wansview_cloud.WansviewClient.async_cameras", side_effect=lambda: _cams()), patch(
        "custom_components.wansview_cloud.api.WansviewClient._post", side_effect=fake_post
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        # Old events are a baseline, not alerts.
        assert hass.states.get("binary_sensor.driveway_motion").state == "off"
        assert not fired
        assert hass.states.get("image.driveway_last_motion") is not None

        other = _alarm(3000)
        other["did"] = "SOMEONE_ELSE"
        alarms.insert(0, other)
        alarms.insert(0, _alarm(2000))
        await entry.runtime_data.events.async_refresh()
        await hass.async_block_till_done()

        assert hass.states.get("binary_sensor.driveway_motion").state == "on"
        assert len(fired) == 1 and fired[0].data["image_url"] == "https://img/2000.jpg"
        ev = hass.states.get("event.driveway_motion_event")
        assert ev.attributes["event_type"] == "motion"
        assert ev.attributes["video_url"] == "https://vid/2000.ts"

        # Same list again: nothing new fires.
        await entry.runtime_data.events.async_refresh()
        await hass.async_block_till_done()
        assert len(fired) == 1
        assert await hass.config_entries.async_unload(entry.entry_id)
