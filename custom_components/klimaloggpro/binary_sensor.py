"""Battery warnings of the TFA KlimaLogg Pro channels."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CHANNELS, CONF_HUMID, CONF_TEMP
from .coordinator import KlimaLoggConfigEntry, KlimaLoggCoordinator
from .entity import KlimaLoggChannelEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KlimaLoggConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up one battery sensor per configured channel."""
    coordinator = entry.runtime_data
    async_add_entities(
        KlimaLoggBatterySensor(coordinator, channel)
        for channel in CHANNELS
        if entry.data.get(CONF_TEMP.format(channel), False)
        or entry.data.get(CONF_HUMID.format(channel), False)
    )


class KlimaLoggBatterySensor(KlimaLoggChannelEntity, BinarySensorEntity):
    """On when the battery of the channel's sensor is low."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: KlimaLoggCoordinator, channel: int) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, f"battery{channel}", channel)
        self._attr_translation_key = (
            "indoor_battery" if channel == 0 else "channel_battery"
        )

    @property
    def available(self) -> bool:
        """Available once the station has sent its alarm data."""
        return super().available and self.channel_data.battery_low is not None

    @property
    def is_on(self) -> bool | None:
        """Return True if the battery is low."""
        return self.channel_data.battery_low
