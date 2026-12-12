"""Base entity for the TFA KlimaLogg Pro integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import ChannelData, KlimaLoggCoordinator


class KlimaLoggEntity(CoordinatorEntity[KlimaLoggCoordinator]):
    """An entity of the KlimaLogg Pro station."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: KlimaLoggCoordinator, unique_suffix: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        transceiver_id = coordinator.transceiver_id
        # Same unique_id format as versions 1.x, so existing entities, their
        # entity IDs and their history are kept.
        self._attr_unique_id = f"{transceiver_id}_{unique_suffix}"
        self._attr_device_info = DeviceInfo(
            # The raw ID (an int) as in 1.x, so the existing device is kept.
            identifiers={(DOMAIN, transceiver_id)},  # type: ignore[arg-type]
            manufacturer=MANUFACTURER,
            model=MODEL,
            name=coordinator.config_entry.title,
        )

    @property
    def available(self) -> bool:
        """Available while the transceiver works and the station sends data."""
        return (
            super().available
            and self.coordinator.data is not None
            and self.coordinator.data.has_data
        )


class KlimaLoggChannelEntity(KlimaLoggEntity):
    """An entity of one channel (0 = base station, 1-8 = remote sensors)."""

    def __init__(
        self, coordinator: KlimaLoggCoordinator, unique_suffix: str, channel: int
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator, unique_suffix)
        self.channel = channel
        self._attr_translation_placeholders = {"channel": str(channel)}

    @property
    def channel_data(self) -> ChannelData:
        """Return the latest data of this entity's channel."""
        return self.coordinator.data.channels[self.channel]
