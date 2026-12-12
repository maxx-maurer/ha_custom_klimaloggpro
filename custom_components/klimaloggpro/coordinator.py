"""Data coordinator for the TFA KlimaLogg Pro integration.

The kloggpro driver talks to the station in its own thread and keeps the
latest data in memory. The coordinator copies that data once per interval,
so all entities share one consistent snapshot and update together.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CHANNELS,
    DOMAIN,
    HUMIDITY_NOT_PRESENT,
    HUMIDITY_OUT_OF_RANGE,
    STALE_AFTER,
    TEMPERATURE_NOT_PRESENT,
    TEMPERATURE_OUT_OF_RANGE,
    UPDATE_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

type KlimaLoggConfigEntry = ConfigEntry[KlimaLoggCoordinator]


@dataclass(frozen=True, slots=True)
class ChannelData:
    """Readings of one channel (0 = base station, 1-8 = remote sensors)."""

    temperature: float | None = None
    temperature_min: float | None = None
    temperature_max: float | None = None
    temperature_min_at: datetime | None = None
    temperature_max_at: datetime | None = None
    humidity: float | None = None
    humidity_min: float | None = None
    humidity_max: float | None = None
    humidity_min_at: datetime | None = None
    humidity_max_at: datetime | None = None
    # A channel is "present" when the station currently has a reading for it.
    # A missing sensor or one with a dead battery reports "not present".
    temperature_present: bool = False
    humidity_present: bool = False
    battery_low: bool | None = None


@dataclass(frozen=True, slots=True)
class KlimaLoggData:
    """One snapshot of everything the station reported."""

    timestamp: int | None = None
    signal_quality: int | None = None
    channels: dict[int, ChannelData] = field(default_factory=dict)

    @property
    def has_data(self) -> bool:
        """Return True once the station has sent its first data."""
        return self.timestamp is not None


def _number(value: Any, not_present: float, out_of_range: float) -> float | None:
    """Return a reading as float, or None for the driver's placeholder values."""
    if not isinstance(value, (int, float)):
        return None
    if value in (not_present, out_of_range):
        return None
    return round(float(value), 1)


def _datetime(value: Any) -> datetime | None:
    return value if isinstance(value, datetime) else None


def _battery_low(alarm_data: Any, channel: int) -> bool | None:
    """Decode the low-battery flag of one channel from the station's alarm bytes."""
    try:
        if channel == 0:
            return bool(alarm_data[1] & 0x80)
        return bool(alarm_data[0] & (1 << (channel - 1)))
    except (IndexError, KeyError, TypeError):
        return None


def parse_current_data(values: dict[str, Any]) -> KlimaLoggData:
    """Turn the driver's flat value dict into a KlimaLoggData snapshot."""
    alarm_data = values.get("AlarmData")
    channels: dict[int, ChannelData] = {}
    for ch in CHANNELS:
        raw_temp = values.get(f"Temp{ch}")
        raw_humid = values.get(f"Humidity{ch}")
        channels[ch] = ChannelData(
            temperature=_number(raw_temp, TEMPERATURE_NOT_PRESENT, TEMPERATURE_OUT_OF_RANGE),
            temperature_min=_number(
                values.get(f"Temp{ch}Min"), TEMPERATURE_NOT_PRESENT, TEMPERATURE_OUT_OF_RANGE
            ),
            temperature_max=_number(
                values.get(f"Temp{ch}Max"), TEMPERATURE_NOT_PRESENT, TEMPERATURE_OUT_OF_RANGE
            ),
            temperature_min_at=_datetime(values.get(f"Temp{ch}MinDT")),
            temperature_max_at=_datetime(values.get(f"Temp{ch}MaxDT")),
            humidity=_number(raw_humid, HUMIDITY_NOT_PRESENT, HUMIDITY_OUT_OF_RANGE),
            humidity_min=_number(
                values.get(f"Humidity{ch}Min"), HUMIDITY_NOT_PRESENT, HUMIDITY_OUT_OF_RANGE
            ),
            humidity_max=_number(
                values.get(f"Humidity{ch}Max"), HUMIDITY_NOT_PRESENT, HUMIDITY_OUT_OF_RANGE
            ),
            humidity_min_at=_datetime(values.get(f"Humidity{ch}MinDT")),
            humidity_max_at=_datetime(values.get(f"Humidity{ch}MaxDT")),
            temperature_present=isinstance(raw_temp, (int, float))
            and raw_temp != TEMPERATURE_NOT_PRESENT,
            humidity_present=isinstance(raw_humid, (int, float))
            and raw_humid != HUMIDITY_NOT_PRESENT,
            battery_low=_battery_low(alarm_data, ch),
        )
    signal = values.get("SignalQuality")
    return KlimaLoggData(
        timestamp=values.get("timestamp"),
        signal_quality=signal if isinstance(signal, int) else None,
        channels=channels,
    )


class KlimaLoggCoordinator(DataUpdateCoordinator[KlimaLoggData]):
    """Copies the driver's latest data for all entities."""

    config_entry: KlimaLoggConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: KlimaLoggConfigEntry,
        driver: Any,
        transceiver_id: int,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
            always_update=False,
        )
        self.driver = driver
        self.transceiver_id = transceiver_id
        self._started = time.time()

    async def _async_update_data(self) -> KlimaLoggData:
        """Take a snapshot of the driver's current data.

        Only reads values the driver's radio thread already holds in memory,
        so it does not block and needs no executor.
        """
        service = getattr(self.driver, "_service", None)
        if service is None or not self.driver.transceiver_is_present():
            raise UpdateFailed("The KlimaLogg Pro USB transceiver is not available")

        data = parse_current_data(dict(service.current.values))
        now = time.time()

        if not data.has_data:
            # Right after start the station has not sent anything yet.
            if now - self._started > STALE_AFTER.total_seconds():
                raise UpdateFailed(
                    "No data from the KlimaLogg Pro station since start; "
                    "hold its 'USB' button for 3 seconds to re-pair"
                )
            return data

        if now - data.timestamp > STALE_AFTER.total_seconds():
            raise UpdateFailed(
                f"No data from the KlimaLogg Pro station for "
                f"{int((now - data.timestamp) // 60)} minutes"
            )
        return data
