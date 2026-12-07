"""Constants for the Wansview Cloud integration."""

DOMAIN = "wansview_cloud"
NAME = "Wansview Cloud"
MANUFACTURER = "Wansview"

CONF_APP = "app"

# The Wansview app and the generic AJCloud app share one backend but identify
# themselves differently. Accounts made in the Wansview app use "wansview".
APP_PROFILES = {
    "wansview": {
        "appName": "wansview",
        "appVendorCode": "WVC",
        "appVersion": "2.0.26012704",
    },
    "ajcloud": {
        "appName": "ajcloud",
        "appVendorCode": "AJC",
        "appVersion": "2.0.26092014",
    },
}
DEFAULT_APP = "wansview"

PORTAL_URL = "https://uac-portal.ajcloud.net/api/v1/account-node-query"
FALLBACK_UAC_URL = "https://uac-us.ajcloud.net/api"
FALLBACK_GATEWAY_URL = "https://cam-gw-us.ajcloud.net/api"

AGENT_NAME = "Pixel 8"
DEFAULT_RTSP_PORT = 554

SCAN_INTERVAL_SECONDS = 120

EVENT_SCAN_SECONDS = 30
MOTION_HOLD_SECONDS = 90
EVENT_MOTION = "wansview_cloud_motion"
