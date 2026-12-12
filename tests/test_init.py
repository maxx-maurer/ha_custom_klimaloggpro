"""Tests for the KlimaLogg Pro integration."""

from datetime import timedelta
import time

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.klimaloggpro.const import DOMAIN
from custom_components.klimaloggpro.coordinator import parse_current_data

from .conftest import make_values, startup_values

ENTRY_DATA = {
    "name": "Klimalogg",
    **{f"sensor_{c}temp": True for c in range(4)},
    **{f"sensor_{c}humid": True for c in range(4)},
}

# The entity IDs in the real installation, created by version 1.x.
EXISTING = {
    "678_temp0": "sensor.indoor_temperature_0",
    "678_humidity0": "sensor.indoor_humidity_0",
    "678_temp1": "sensor.temperature_1",
    "678_temp2": "sensor.temperature_2",
    "678_temp3": "sensor.temperature_3",
    "678_humidity1": "sensor.humidity_1",
    "678_humidity2": "sensor.humidity_2",
    "678_humidity3": "sensor.humidity_3",
}


async def _setup(hass, fake_driver, preexisting=True):
    entry = MockConfigEntry(domain=DOMAIN, title="Klimalogg", data=ENTRY_DATA)
    entry.add_to_hass(hass)
    if preexisting:
        dev_reg = dr.async_get(hass)
        device = dev_reg.async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={(DOMAIN, 678)}
        )
        dev_reg.async_update_device(device.id, area_id="living_room")
        ent_reg = er.async_get(hass)
        for uid, entity_id in EXISTING.items():
            ent_reg.async_get_or_create(
                "sensor", DOMAIN, uid, config_entry=entry, device_id=device.id,
                suggested_object_id=entity_id.split(".", 1)[1],
            )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_setup_keeps_entities_and_device(hass: HomeAssistant, fake_driver) -> None:
    entry = await _setup(hass, fake_driver)
    assert entry.state is ConfigEntryState.LOADED

    ent_reg = er.async_get(hass)
    for uid, entity_id in EXISTING.items():
        assert ent_reg.async_get_entity_id("sensor", DOMAIN, uid) == entity_id

    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 1
    device = devices[0]
    assert device.identifiers == {(DOMAIN, 678)}
    assert device.area_id == "living_room"
    assert device.manufacturer == "TFA Dostmann"
    assert device.model == "KlimaLogg Pro"
    assert device.name == "Klimalogg"

    # A user-set name shows exactly as entered (no device-name prefix).
    ent_reg = er.async_get(hass)
    ent_reg.async_update_entity("sensor.temperature_1", name="Temperature Balcony")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.temperature_1").attributes["friendly_name"] == "Temperature Balcony"
    assert ent_reg.async_get("sensor.temperature_1").has_entity_name is False

    state = hass.states.get("sensor.indoor_temperature_0")
    assert state.state == "23.1"
    assert state.attributes["unit_of_measurement"] == "°C"
    assert state.attributes["device_class"] == "temperature"
    assert state.attributes["state_class"] == "measurement"
    assert state.attributes["max_temp"] == 28.1
    assert state.attributes["min_temp_dt"].year == 2026
    assert "battery_status" not in state.attributes
    assert "signal_strength" not in state.attributes

    hum = hass.states.get("sensor.humidity_2")
    assert hum.state == "54.0"
    assert hum.attributes["device_class"] == "humidity"


async def test_new_entities(hass: HomeAssistant, fake_driver) -> None:
    await _setup(hass, fake_driver)
    ent_reg = er.async_get(hass)
    sig = ent_reg.async_get_entity_id("sensor", DOMAIN, "678_signal_quality")
    assert hass.states.get(sig).state == "100"
    for ch, expected in ((0, "off"), (1, "off"), (2, "on"), (3, "off")):
        eid = ent_reg.async_get_entity_id("binary_sensor", DOMAIN, f"678_battery{ch}")
        assert eid, ch
        state = hass.states.get(eid)
        assert state.state == expected, (ch, state)
        assert state.attributes["device_class"] == "battery"
    assert ent_reg.async_get_entity_id("binary_sensor", DOMAIN, "678_battery4") is None


async def test_startup_without_data_has_no_errors(
    hass: HomeAssistant, fake_driver, caplog
) -> None:
    """The real driver starts without data and with broken keys: no errors."""
    original_init = fake_driver.__init__

    def init(self):
        original_init(self)
        self.set_values(startup_values())

    fake_driver.__init__ = init
    try:
        entry = await _setup(hass, fake_driver)
    finally:
        fake_driver.__init__ = original_init
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.temperature_1").state == STATE_UNAVAILABLE
    assert not [r for r in caplog.records if r.levelname == "ERROR"]

    # First data arrives
    fake_driver.instances[0].set_values(make_values())
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.temperature_1").state == "12.3"


async def test_channel_lost_only_that_channel_unavailable(
    hass: HomeAssistant, fake_driver
) -> None:
    await _setup(hass, fake_driver)
    fake_driver.instances[0].set_values(make_values(Temp1=81.1, Humidity1=110.0))
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.temperature_1").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.humidity_1").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.temperature_2").state == "22.6"


async def test_out_of_range_is_unknown(hass: HomeAssistant, fake_driver) -> None:
    await _setup(hass, fake_driver)
    fake_driver.instances[0].set_values(make_values(Temp3=136.0))
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.temperature_3").state == "unknown"


async def test_stale_data_makes_all_unavailable(hass: HomeAssistant, fake_driver) -> None:
    await _setup(hass, fake_driver)
    fake_driver.instances[0].set_values(make_values(timestamp=int(time.time()) - 600))
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.indoor_temperature_0").state == STATE_UNAVAILABLE
    # Recovers
    fake_driver.instances[0].set_values(make_values())
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=62))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.indoor_temperature_0").state == "23.1"


async def test_missing_transceiver_retries(hass: HomeAssistant, fake_driver) -> None:
    fake_driver.fail_open = True
    entry = MockConfigEntry(domain=DOMAIN, title="Klimalogg", data=ENTRY_DATA)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_unload_and_reload_release_usb(hass: HomeAssistant, fake_driver) -> None:
    entry = await _setup(hass, fake_driver)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert fake_driver.instances[0].shutdown_calls == 1
    assert len(fake_driver.instances) == 2
    assert hass.states.get("sensor.temperature_2").state == "22.6"
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert fake_driver.instances[1].shutdown_calls == 1
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_stop_releases_usb_once(hass: HomeAssistant, fake_driver) -> None:
    entry = await _setup(hass, fake_driver)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert fake_driver.instances[0].shutdown_calls == 1
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert fake_driver.instances[0].shutdown_calls == 1


def test_parse_rounding_and_battery() -> None:
    data = parse_current_data(make_values())
    assert data.channels[0].temperature == 23.1
    assert data.channels[2].battery_low is True
    assert data.channels[1].battery_low is False
    assert data.channels[5].temperature is None
    assert data.channels[5].temperature_present is False
    alarm = bytes([0, 0x80] + [0] * 10)
    assert parse_current_data(make_values(AlarmData=alarm)).channels[0].battery_low is True
    assert parse_current_data(startup_values()).channels[0].battery_low is None


async def test_diagnostics(hass: HomeAssistant, fake_driver) -> None:
    from custom_components.klimaloggpro.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    entry = await _setup(hass, fake_driver)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["transceiver_id"] == 678
    assert diag["data"]["channels"][1]["temperature"] == 12.3


async def test_config_flow(hass: HomeAssistant, fake_driver) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == "form"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": "ab"}
    )
    assert result["errors"] == {"name": "name_too_short"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": "Klimalogg", "sensor_1temp": True}
    )
    assert result["type"] == "create_entry"
    assert result["data"]["sensor_0temp"] is True
    await hass.async_block_till_done()
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == "abort"
    assert result["reason"] == "single_instance_allowed"


async def test_entity_names(hass: HomeAssistant, fake_driver) -> None:
    await _setup(hass, fake_driver, preexisting=False)
    assert hass.states.get("sensor.klimalogg_signal_quality") is not None
    assert hass.states.get("sensor.klimalogg_channel_1_temperature").state == "12.3"
    assert hass.states.get("sensor.klimalogg_indoor_humidity") is not None
    ent_reg = er.async_get(hass)
    entry = ent_reg.async_get("sensor.klimalogg_channel_1_temperature")
    assert entry.has_entity_name is False
    assert entry.original_name == "Klimalogg Channel 1 temperature"
    assert ent_reg.async_get("sensor.klimalogg_signal_quality").has_entity_name
    assert hass.states.get("binary_sensor.klimalogg_channel_2_battery").state == "on"
    assert hass.states.get("binary_sensor.klimalogg_indoor_battery").state == "off"
