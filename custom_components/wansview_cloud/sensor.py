"""Diagnostic sensors: Wi-Fi signal, local IP, battery."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WansviewConfigEntry
from .api import WansviewCamera
from .entity import WansviewEntity


@dataclass(frozen=True, kw_only=True)
class WVSensor(SensorEntityDescription):
    value: Callable[[WansviewCamera], object]


SENSORS = (
    WVSensor(
        key="wifi_signal", translation_key="wifi_signal", native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT, entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:wifi", value=lambda c: c.wifi_signal,
    ),
    WVSensor(
        key="local_ip", translation_key="local_ip", entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:ip-network", value=lambda c: c.local_ip,
    ),
    WVSensor(
        key="battery", device_class=SensorDeviceClass.BATTERY, native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT, value=lambda c: c.battery,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: WansviewConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        WansviewSensor(coordinator, did, desc)
        for did, cam in coordinator.data.items()
        for desc in SENSORS
        if desc.value(cam) is not None
    )


class WansviewSensor(WansviewEntity, SensorEntity):
    entity_description: WVSensor

    def __init__(self, coordinator, device_id: str, desc: WVSensor) -> None:
        super().__init__(coordinator, device_id, desc.key)
        self.entity_description = desc

    @property
    def native_value(self):
        return self.entity_description.value(self.cam)
