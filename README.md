# Wansview Cloud for Home Assistant

Unofficial integration for Wansview cameras that only work through the Wansview
cloud app (AJCloud platform). Not affiliated with Wansview or AJCloud.

## What it does

- Signs in with your Wansview app account and finds every camera on it
  (US, EU and other regions are picked automatically).
- **Local RTSP stream switch.** Many Wansview cameras have an RTSP server the
  app never shows. Turning this switch on asks the camera, through the cloud,
  to start it. The camera then streams on your LAN at
  `rtsp://<camera-ip>:554/live/ch0`, ready for Frigate.
- **Camera entity.** Uses the local RTSP stream when it is on, otherwise the
  latest cloud snapshot.
- **Motion events** (polled every 30 s from the cloud event list): a `Motion`
  binary sensor that stays on for 90 s after each new event (works with
  Alarmo), a `Motion event` entity, a `Last motion` image, and a
  `wansview_cloud_motion` bus event carrying `image_url`, `video_url` and tags.
- Floodlight (light) and siren (switch) on models that have them.
- Online sensor, Wi-Fi signal, local IP and (where reported) battery.
- Camera attributes show `rtsp_supported`, `rtsp_enabled` and the raw
  `capability` list, so you can tell at a glance whether a model can stream
  locally at all. Battery and solar models usually cannot.
- Diagnostics download with passwords, tokens and URLs removed.

## Install

1. Home Assistant: **Settings → Marketplace** (HACS) → **Add from link** →
   this repository, category **Integration**. Download, then restart.
2. **Settings → Devices & services → Add integration → Wansview Cloud**.
3. Enter the Wansview app email and password, and pick the app you used
   (`wansview` for the Wansview app).

## Notes

- RTSP without a login is open to anything on your LAN. Keep the cameras on a
  network you trust.
- The cloud is polled every 2 minutes.
- Motion events come from the same `alarms-survey` list the app shows, so a
  camera only reports what its own motion/person detection uploads.
- Sign-in and request signing follow the protocol documented by
  [ha-ajcloud-feeder](https://github.com/Mffff4/ha-ajcloud-feeder) (MIT).
