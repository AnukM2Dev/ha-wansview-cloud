"""Small async client for the Wansview / AJCloud cloud API.

The sign-in flow and request signing follow the protocol documented by the
MIT-licensed ha-ajcloud-feeder project (https://github.com/Mffff4/ha-ajcloud-feeder).
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import hashlib
import hmac
import json
import logging
import os
import time
from typing import Any
from urllib.parse import quote, urlparse
import uuid

import aiohttp
from nacl.public import Box, PrivateKey, PublicKey

from .const import (
    AGENT_NAME,
    APP_PROFILES,
    DEFAULT_APP,
    DEFAULT_RTSP_PORT,
    FALLBACK_GATEWAY_URL,
    FALLBACK_UAC_URL,
    PORTAL_URL,
)

_LOGGER = logging.getLogger(__name__)
_TIMEOUT = aiohttp.ClientTimeout(total=20)
_TOKEN_ERRORS = {1000, 1001, 1002, 1003, 1004, 1005}


class WansviewError(Exception):
    """Cloud request failed."""


class WansviewAuthError(WansviewError):
    """Sign-in failed or the session cannot be renewed."""


def _as_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value:
        try:
            parsed = json.loads(value)
        except ValueError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _decode_local(value: Any) -> str | None:
    """Local account fields are sometimes base64, sometimes plain text."""
    if value in (None, ""):
        return None
    raw = str(value)
    try:
        decoded = base64.b64decode(raw, validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return raw
    return decoded if decoded.isprintable() and decoded else raw


@dataclass
class WansviewCamera:
    """One camera as the cloud reports it."""

    device_id: str
    listing: dict[str, Any]
    info: dict[str, Any] = field(default_factory=dict)
    gateway: str | None = None
    emc: str | None = None

    # ----- identity -----
    @property
    def base(self) -> dict[str, Any]:
        return _as_dict(self.info.get("base"))

    @property
    def name(self) -> str:
        for src in (self.listing, self.base):
            for key in ("aliasName", "deviceName", "nickName", "name"):
                if src.get(key):
                    return str(src[key]).strip()
        return self.device_id

    @property
    def model(self) -> str | None:
        return self.base.get("prodName") or self.listing.get("prodName") or self.base.get("model")

    @property
    def firmware(self) -> str | None:
        return self.base.get("fwVersion") or self.listing.get("fwVersion")

    @property
    def capability(self) -> dict[str, Any]:
        return _as_dict(self.info.get("capability"))

    @property
    def status_raw(self) -> dict[str, Any]:
        return {"onlineStatus": self.base.get("onlineStatus"), "conStatus": self.listing.get("conStatus")}

    @property
    def online(self) -> bool:
        if "onlineStatus" in self.base:
            return str(self.base.get("onlineStatus")) == "2"
        return str(self.listing.get("conStatus", "1")) == "1"

    # ----- network / power -----
    @property
    def network(self) -> dict[str, Any]:
        return _as_dict(self.info.get("networkConfig"))

    @property
    def local_ip(self) -> str | None:
        return self.network.get("localIp") or None

    @property
    def wifi_signal(self) -> int | None:
        try:
            return int(self.network.get("wifiSignal"))
        except (TypeError, ValueError):
            return None

    @property
    def is_battery_model(self) -> bool:
        return str(self.capability.get("battery", "0")) == "1"

    @property
    def power_info(self) -> dict[str, Any]:
        """Battery/charging fields the cloud reports, whatever they are called."""
        words = ("batt", "charg", "power", "solar", "volt")
        return {k: v for k, v in self.base.items() if any(w in k.lower() for w in words) and not isinstance(v, (dict, list))}

    @property
    def battery(self) -> int | None:
        for src in (self.base, _as_dict(self.info.get("powerConfig")), _as_dict(self.info.get("batteryConfig"))):
            for key in ("battery", "batteryLevel", "batteryPercent", "batteryCapacity", "batPercent", "power", "electricity"):
                try:
                    if src.get(key) not in (None, ""):
                        return int(src[key])
                except (TypeError, ValueError):
                    continue
        return None

    # ----- RTSP -----
    @property
    def rtsp_config(self) -> dict[str, Any]:
        return _as_dict(self.info.get("rtspConfig"))

    @property
    def rtsp_supported(self) -> bool | None:
        """True/False if the camera says so, None if it does not report it."""
        cap = self.capability
        for key in ("localRtsp", "rtsp", "supportRtsp"):
            if key in cap:
                return str(cap[key]) in ("1", "true", "True")
        if self.rtsp_config:
            return True
        return None

    @property
    def rtsp_enabled(self) -> bool:
        return str(self.rtsp_config.get("enable", "0")) in ("1", "true", "True")

    @property
    def rtsp_port(self) -> int:
        try:
            return int(self.rtsp_config.get("port") or DEFAULT_RTSP_PORT)
        except (TypeError, ValueError):
            return DEFAULT_RTSP_PORT

    @property
    def rtsp_requires_login(self) -> bool:
        return str(self.rtsp_config.get("verify", "0")) in ("1", "true", "True")

    def rtsp_url(self, include_credentials: bool = True) -> str | None:
        # Battery models carry a default rtspConfig but have no RTSP server.
        if self.rtsp_supported is False or not (self.rtsp_enabled and self.local_ip):
            return None
        auth = ""
        if self.rtsp_requires_login and include_credentials:
            acct = _as_dict(self.info.get("localAccountConfig"))
            user, pwd = _decode_local(acct.get("username")), _decode_local(acct.get("password"))
            if user and pwd is not None:
                auth = f"{quote(user, safe='')}:{quote(pwd, safe='')}@"
        return f"rtsp://{auth}{self.local_ip}:{self.rtsp_port}/live/ch0"

    # ----- floodlight / siren -----
    def _toggle(self, section: str) -> bool | None:
        val = _as_dict(self.info.get(section)).get("toggle")
        return None if val is None else str(val).lower() in ("on", "1", "true")

    @property
    def has_floodlight(self) -> bool:
        return str(self.capability.get("floodlight", "0")) == "1"

    @property
    def floodlight_on(self) -> bool | None:
        return self._toggle("floodlightConfig")

    @property
    def has_siren(self) -> bool:
        return str(self.capability.get("siren", "0")) == "1"

    @property
    def siren_on(self) -> bool | None:
        return self._toggle("sirenConfig")

    @property
    def snapshot_url(self) -> str | None:
        return self.base.get("snapshotUrl") or self.listing.get("snapshotUrl") or None


class WansviewClient:
    """Signed JSON client for the cloud."""

    def __init__(self, session: aiohttp.ClientSession, username: str, password: str, app: str = DEFAULT_APP) -> None:
        self._session = session
        self._username = username
        self._password = password
        self._profile = APP_PROFILES.get(app, APP_PROFILES[DEFAULT_APP])
        self._agent_token = str(uuid.uuid4())
        self.uac_url: str = ""
        self.country = "US"
        self.continent = "NA"
        self._access: str | None = None
        self._sign: str | None = None
        self._expires = 0.0
        self.uid: str | None = None

    # ----- plumbing -----
    def _meta(self, device_id: str | None = None) -> dict[str, Any]:
        meta: dict[str, Any] = {
            "locale": "en",
            "localtz": -int(time.timezone / 60) if time.timezone else 0,
            **self._profile,
            "agentName": AGENT_NAME,
            "appCountryCode": self.country,
            "appContinentCode": self.continent,
        }
        if self._access:
            meta["accessToken"] = self._access
            meta["token"] = self._access
        if device_id:
            meta["deviceId"] = device_id
        return meta

    def _headers(self, url: str, body: str) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if not (self._access and self._sign):
            return headers
        ts = str(int(time.time() * 1000) + 1000)

        def h(text: str) -> str:
            return hashlib.sha256(text.encode()).hexdigest()

        to_sign = f"HMAC-SHA256\n{ts}\n" + h(f"POST\n{urlparse(url).path}\n{h(body)}\n")
        sig = base64.urlsafe_b64encode(hmac.new(self._sign.encode(), to_sign.encode(), hashlib.sha256).digest())
        headers["X-UAC-Signature"] = f"UAC1-HMAC-SHA256;{ts};{sig.decode().rstrip('=')}"
        headers["Authorization"] = f"Bearer {self._access}"
        return headers

    async def _post(self, url: str, data: dict[str, Any], device_id: str | None = None, *, retry: bool = True) -> dict[str, Any]:
        body = json.dumps({"meta": self._meta(device_id), "data": data}, separators=(",", ":"))
        try:
            async with self._session.post(url, data=body, headers=self._headers(url, body), timeout=_TIMEOUT) as resp:
                status = resp.status
                res = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise WansviewError(f"Request to {urlparse(url).path} failed: {err}") from err
        code = res.get("code") if isinstance(res, dict) else None
        if retry and self._access and (code in _TOKEN_ERRORS or status in (401, 403)):
            _LOGGER.debug("Session expired (code %s), signing in again", code)
            self._access = None
            await self.async_login()
            return await self._post(url, data, device_id, retry=False)
        if not isinstance(res, dict):
            raise WansviewError("Unexpected reply")
        return res

    # ----- account -----
    async def _resolve_node(self) -> None:
        payload = {
            "meta": {"appName": self._profile["appName"], "appVendorCode": self._profile["appVendorCode"]},
            "data": {"username": self._username, "accountType": "email"},
        }
        try:
            async with self._session.post(PORTAL_URL, json=payload, timeout=_TIMEOUT) as resp:
                res = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise WansviewError(f"Cannot reach Wansview cloud: {err}") from err
        result = res.get("result") or {}
        if res.get("code") != 0 or not result.get("uacNodeUrl"):
            _LOGGER.debug("Node lookup gave code %s, using US default", res.get("code"))
            self.uac_url = FALLBACK_UAC_URL
            return
        self.uac_url = result["uacNodeUrl"].rstrip("/")
        self.country = result.get("crCode") or self.country
        self.continent = result.get("ctCode") or self.continent

    async def async_login(self) -> None:
        if not self.uac_url:
            await self._resolve_node()
        self._access = self._sign = None
        common = {
            "origin": "mobile phone",
            "osName": "android",
            "agentName": AGENT_NAME,
            "agentToken": self._agent_token,
            "username": self._username,
            "appVendorCode": self._profile["appVendorCode"],
        }
        ch = await self._post(f"{self.uac_url}/v3/outer-challenge", {**common, "action": "signin"}, retry=False)
        result = ch.get("result") or {}
        if ch.get("code") != 0 or not result.get("serverPubKey"):
            raise WansviewAuthError(f"Sign-in challenge refused ({ch.get('code')}: {ch.get('message')})")
        nonce = os.urandom(24)
        box = Box(PrivateKey(base64.b64decode(result["clientSecretKey"])), PublicKey(base64.b64decode(result["serverPubKey"])))
        enc = box.encrypt(self._password.encode(), nonce).ciphertext
        si = await self._post(
            f"{self.uac_url}/v1/signin",
            {
                **common,
                "modelName": AGENT_NAME,
                "grantType": "password",
                "scope": "all",
                "password": base64.b64encode(enc).decode(),
                "nonce": base64.b64encode(nonce).decode(),
                "clientPubKey": result.get("clientPubKey", ""),
            },
            retry=False,
        )
        s = si.get("result") or {}
        if si.get("code") != 0 or not s.get("accessToken"):
            raise WansviewAuthError(f"Sign-in refused ({si.get('code')}: {si.get('message')})")
        self._access, self._sign, self.uid = s["accessToken"], s.get("signToken"), s.get("uid")
        self._expires = time.time() + int(s.get("accessExpiresIn", 7200)) - 120
        ident = s.get("ident") or {}
        self.country = (ident.get("region") or self.country).upper()
        self.continent = ident.get("continent") or self.continent

    async def _ensure(self) -> None:
        if not self._access or time.time() > self._expires:
            await self.async_login()

    # ----- cameras -----
    async def async_cameras(self) -> dict[str, WansviewCamera]:
        await self._ensure()
        res = await self._post(f"{self.uac_url}/v3/device-list", {})
        if res.get("code") != 0:
            raise WansviewError(f"Device list failed ({res.get('code')}: {res.get('message')})")
        result = res.get("result") or {}
        cams: dict[str, WansviewCamera] = {}
        for key in ("conDevices", "devices", "deviceList"):
            for item in result.get(key) or []:
                if isinstance(item, dict) and item.get("deviceId"):
                    cams[item["deviceId"]] = WansviewCamera(item["deviceId"], item)
        for gen in result.get("devGenerals") or []:
            did = gen.get("deviceId")
            if did in cams:
                cfg = _as_dict(_as_dict(gen.get("context")).get("config"))
                cams[did].gateway = cfg.get("appGatewayUrl") or cfg.get("devGatewayUrl")
                cams[did].emc = cfg.get("appEmcUrl")
                for k, v in gen.items():
                    cams[did].listing.setdefault(k, v)
        await self._fill_infos(cams)
        return cams

    def _gateway(self, cam: WansviewCamera | None) -> str:
        gw = (cam.gateway if cam else None) or FALLBACK_GATEWAY_URL
        if "://" not in gw:
            gw = "https://" + gw
        return gw.split("/api")[0].rstrip("/") + "/api"

    async def _fill_infos(self, cams: dict[str, WansviewCamera]) -> None:
        by_gw: dict[str, list[WansviewCamera]] = {}
        for cam in cams.values():
            by_gw.setdefault(self._gateway(cam), []).append(cam)
        for gw, group in by_gw.items():
            payloads = (
                {"devices": [{"did": c.device_id, "scopes": [], "isShare": bool(c.listing.get("isShare"))} for c in group]},
                {"devices": [{"deviceId": c.device_id, "deviceType": 1} for c in group]},
            )
            for payload in payloads:
                try:
                    res = await self._post(f"{gw}/v1/fetch-infos", payload)
                except WansviewError as err:
                    _LOGGER.debug("fetch-infos failed on %s: %s", gw, err)
                    continue
                infos = (res.get("result") or {}).get("infos") or []
                if res.get("code") != 0 or not infos:
                    continue
                for item in infos:
                    did = item.get("did") or item.get("deviceId")
                    if did in cams:
                        cams[did].info = _as_dict(item.get("info"))
                break

    async def async_set_rtsp(self, cam: WansviewCamera, enable: bool) -> None:
        """Turn the camera's own local RTSP server on or off."""
        verify = "1" if cam.rtsp_requires_login else "0"
        res = await self._post(
            f"{self._gateway(cam)}/v1/rtsp-config",
            {"deviceId": cam.device_id, "enable": "1" if enable else "0", "port": str(cam.rtsp_port), "verify": verify},
            device_id=cam.device_id,
        )
        if res.get("code") != 0:
            raise WansviewError(f"Camera refused RTSP change ({res.get('code')}: {res.get('message')})")

    async def _control(self, cam: WansviewCamera, path: str, data: dict[str, Any], section: str) -> None:
        res = await self._post(f"{self._gateway(cam)}/v1/{path}", data, device_id=cam.device_id)
        if res.get("code") != 0:
            raise WansviewError(f"Camera refused {path} ({res.get('code')}: {res.get('message')})")
        cfg = cam.info.setdefault(section, {})
        if isinstance(cfg, dict):
            cfg.update({k: str(v) for k, v in data.items()})

    async def async_set_floodlight(self, cam: WansviewCamera, on: bool) -> None:
        try:
            brightness = int(_as_dict(cam.info.get("floodlightConfig")).get("brightness") or 1)
        except (TypeError, ValueError):
            brightness = 1
        await self._control(cam, "floodlight-control", {"toggle": "on" if on else "off", "brightness": brightness}, "floodlightConfig")

    async def async_set_siren(self, cam: WansviewCamera, on: bool) -> None:
        await self._control(cam, "siren-control", {"toggle": "on" if on else "off"}, "sirenConfig")

    async def async_alarms(self, cam: WansviewCamera) -> list[dict[str, Any]]:
        """Motion events the camera uploaded, newest first, each with signed image/clip URLs."""
        if not cam.emc:
            return []
        emc = cam.emc if "://" in cam.emc else "https://" + cam.emc
        res = await self._post(f"{emc.rstrip('/')}/v1/alarms-survey", {"deviceId": cam.device_id}, device_id=cam.device_id)
        if res.get("code") != 0:
            raise WansviewError(f"Event list failed ({res.get('code')}: {res.get('message')})")
        alarms = (res.get("result") or {}).get("alarms")
        if not isinstance(alarms, list):
            return []
        # The list can cover the whole account: keep this camera's events only.
        return [
            a for a in alarms
            if isinstance(a, dict) and str(a.get("did") or a.get("deviceId") or cam.device_id) == cam.device_id
        ]

    async def async_fetch_image(self, url: str) -> bytes | None:
        try:
            async with self._session.get(url, timeout=_TIMEOUT) as resp:
                if resp.status == 200:
                    return await resp.read()
        except (aiohttp.ClientError, TimeoutError):
            return None
        return None
