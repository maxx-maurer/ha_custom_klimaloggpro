"""Diagnostics for the TFA KlimaLogg Pro integration."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import KlimaLoggConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: KlimaLoggConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    driver = coordinator.driver
    try:
        last_contact = driver.get_last_contact()
        paired = driver.transceiver_is_paired()
    except Exception:  # noqa: BLE001 - diagnostics must not fail
        last_contact = paired = None
    return {
        "entry_data": dict(entry.data),
        "transceiver_id": coordinator.transceiver_id,
        "transceiver_paired": paired,
        "last_contact": last_contact,
        "last_update_success": coordinator.last_update_success,
        "data": asdict(coordinator.data) if coordinator.data else None,
    }
