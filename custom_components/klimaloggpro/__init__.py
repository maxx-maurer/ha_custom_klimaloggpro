"""The TFA KlimaLogg Pro integration."""

from __future__ import annotations

import logging

from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .coordinator import KlimaLoggConfigEntry, KlimaLoggCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]


def _start_driver():
    """Open the USB transceiver and start the driver's radio thread.

    Blocking: runs in the executor.
    """
    # Imported here so that a missing or broken library only affects this
    # integration's setup and not the import of the whole package.
    from kloggpro.klimalogg import KlimaLoggDriver  # noqa: PLC0415

    driver = KlimaLoggDriver()
    driver.clear_wait_at_start()
    return driver


def _stop_driver(driver) -> None:
    """Stop the radio thread and release the USB transceiver (blocking)."""
    if getattr(driver, "_service", None) is None:
        return  # already stopped
    driver.shutDown()


async def async_setup_entry(hass: HomeAssistant, entry: KlimaLoggConfigEntry) -> bool:
    """Set up KlimaLogg Pro from a config entry."""
    try:
        driver = await hass.async_add_executor_job(_start_driver)
    except Exception as err:
        # Typically "Unable to find transceiver on USB" or a USB permission
        # problem. Home Assistant retries the setup later on its own.
        raise ConfigEntryNotReady(
            f"Cannot start the KlimaLogg Pro USB transceiver: {err}"
        ) from err

    transceiver_id = driver.get_transceiver_id()
    if transceiver_id is None:
        await hass.async_add_executor_job(_stop_driver, driver)
        raise ConfigEntryNotReady("The USB transceiver did not report its ID")

    coordinator = KlimaLoggCoordinator(hass, entry, driver, transceiver_id)
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        await hass.async_add_executor_job(_stop_driver, driver)
        raise
    entry.runtime_data = coordinator

    async def _async_stop_driver(_event: Event | None = None) -> None:
        await hass.async_add_executor_job(_stop_driver, driver)

    # Release the USB interface on shutdown and on unload/reload.
    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _async_stop_driver)
    )
    entry.async_on_unload(_async_stop_driver)

    _LOGGER.info(
        "KlimaLogg Pro transceiver %s started; if no data arrives, hold the "
        "'USB' button on the station for 3 seconds",
        transceiver_id,
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: KlimaLoggConfigEntry) -> bool:
    """Unload a config entry; the driver is stopped by the on_unload callback."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

