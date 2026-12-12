"""Temperature, humidity and signal sensors of the TFA KlimaLogg Pro."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CHANNELS, CONF_HUMID, CONF_TEMP
from .coordinator import KlimaLoggConfigEntry, KlimaLoggCoordinator
from .entity import KlimaLoggChannelEntity, KlimaLoggEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KlimaLoggConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors selected in the config entry."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [KlimaLoggSignalSensor(coordinator)]
    for channel in CHANNELS:
        if entry.data.get(CONF_TEMP.format(channel), False):
            entities.append(KlimaLoggTemperatureSensor(coordinator, channel))
        if entry.data.get(CONF_HUMID.format(channel), False):
            entities.append(KlimaLoggHumiditySensor(coordinator, channel))
    async_add_entities(entities)


class _LegacyNamedSensor(KlimaLoggChannelEntity, SensorEntity):
    """Temperature and humidity sensors keep the naming style of version 1.x.

    With has_entity_name, Home Assistant (2026.12+) puts the device name in
    front of a name the user has set ("Klimalogg Temperature Balcony"). These
    sensors existed before and usually carry user-set names, so their name is
    a complete name instead, and a user-set name shows exactly as entered.
    """

    _attr_has_entity_name = False

    def __init__(
        self,
        coordinator: KlimaLoggCoordinator,
        unique_suffix: str,
        channel: int,
        what: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, unique_suffix, channel)
        place = "Indoor" if channel == 0 else f"Channel {channel}"
        self._attr_name = f"{coordinator.config_entry.title} {place} {what}"


class KlimaLoggTemperatureSensor(_LegacyNamedSensor):
    """Temperature of one channel."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: KlimaLoggCoordinator, channel: int) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, f"temp{channel}", channel, "temperature")
        self._attr_translation_key = (
            "indoor_temperature" if channel == 0 else "channel_temperature"
        )

    @property
    def available(self) -> bool:
        """Unavailable while the station has no reading for this channel."""
        return super().available and self.channel_data.temperature_present

    @property
    def native_value(self) -> float | None:
        """Return the temperature."""
        return self.channel_data.temperature

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the minimum and maximum the station has stored."""
        data = self.channel_data
        return {
            "min_temp": data.temperature_min,
            "min_temp_dt": data.temperature_min_at,
            "max_temp": data.temperature_max,
            "max_temp_dt": data.temperature_max_at,
        }


class KlimaLoggHumiditySensor(_LegacyNamedSensor):
    """Relative humidity of one channel."""

    _attr_device_class = SensorDeviceClass.HUMIDITY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: KlimaLoggCoordinator, channel: int) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, f"humidity{channel}", channel, "humidity")
        self._attr_translation_key = (
            "indoor_humidity" if channel == 0 else "channel_humidity"
        )

    @property
    def available(self) -> bool:
        """Unavailable while the station has no reading for this channel."""
        return super().available and self.channel_data.humidity_present

    @property
    def native_value(self) -> float | None:
        """Return the relative humidity."""
        return self.channel_data.humidity

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the minimum and maximum the station has stored."""
        data = self.channel_data
        return {
            "min_humidity": data.humidity_min,
            "min_humidity_dt": data.humidity_min_at,
            "max_humidity": data.humidity_max,
            "max_humidity_dt": data.humidity_max_at,
        }


class KlimaLoggSignalSensor(KlimaLoggEntity, SensorEntity):
    """Radio link quality between the station and the USB transceiver."""

    _attr_translation_key = "signal_quality"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, coordinator: KlimaLoggCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, "signal_quality")

    @property
    def native_value(self) -> int | None:
        """Return the link quality in percent."""
        return self.coordinator.data.signal_quality
