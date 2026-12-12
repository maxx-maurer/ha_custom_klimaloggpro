"""Long-term statistics continue seamlessly from version 1.x."""

from datetime import timedelta

import pytest

from homeassistant.components.recorder.statistics import (
    list_statistic_ids,
    statistics_during_period,
    validate_statistics,
)
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
    do_adhoc_statistics,
)

from .test_init import EXISTING, _setup


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder must start before Home Assistant in this module."""
    yield


# State attributes exactly as version 1.0.2 wrote them (state is a string).
OLD_STATES = {
    "sensor.indoor_temperature_0": ("22.9", "°C", "temperature"),
    "sensor.indoor_humidity_0": ("55", "%", "humidity"),
    "sensor.temperature_1": ("12.0", "°C", "temperature"),
    "sensor.temperature_2": ("22.4", "°C", "temperature"),
    "sensor.temperature_3": ("21.0", "°C", "temperature"),
    "sensor.humidity_1": ("60", "%", "humidity"),
    "sensor.humidity_2": ("53", "%", "humidity"),
    "sensor.humidity_3": ("35", "%", "humidity"),
}
# Values the simulated station sends after the upgrade (see conftest).
NEW_VALUES = {
    "sensor.indoor_temperature_0": 23.1,
    "sensor.indoor_humidity_0": 56.0,
    "sensor.temperature_1": 12.3,
    "sensor.temperature_2": 22.6,
    "sensor.temperature_3": 21.3,
    "sensor.humidity_1": 59.0,
    "sensor.humidity_2": 54.0,
    "sensor.humidity_3": 36.0,
}


async def test_long_term_statistics_continue(
    recorder_mock, hass: HomeAssistant, fake_driver, freezer
) -> None:
    await async_setup_component(hass, "sensor", {})
    period1 = dt_util.utcnow().replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    period2 = period1 + timedelta(minutes=5)

    # Period 1: the old integration (1.0.2) writes its states.
    freezer.move_to(period1 + timedelta(seconds=30))
    for entity_id, (state, unit, device_class) in OLD_STATES.items():
        hass.states.async_set(
            entity_id,
            state,
            {
                "unit_of_measurement": unit,
                "device_class": device_class,
                "state_class": "measurement",
                "battery_status": "OK",
                "signal_strength": 100,
            },
        )
    await async_wait_recording_done(hass)
    for entity_id in OLD_STATES:
        hass.states.async_remove(entity_id)

    # Period 2: the new integration (2.0.0) takes over the same entities.
    freezer.move_to(period2 + timedelta(seconds=30))
    await _setup(hass, fake_driver)
    await async_wait_recording_done(hass)
    for entity_id, value in NEW_VALUES.items():
        assert float(hass.states.get(entity_id).state) == value

    freezer.move_to(period2 + timedelta(minutes=6))
    do_adhoc_statistics(hass, start=period1)
    await async_wait_recording_done(hass)
    do_adhoc_statistics(hass, start=period2)
    await async_wait_recording_done(hass)

    ids = set(OLD_STATES)
    stats = await hass.async_add_executor_job(
        statistics_during_period, hass, period1, None, ids, "5minute", None,
        {"mean", "min", "max"},
    )
    for entity_id, (old, _unit, _dc) in OLD_STATES.items():
        rows = stats[entity_id]
        assert len(rows) == 2, entity_id  # both periods, one continuous series
        assert rows[0]["mean"] == float(old)
        # time-weighted: the old value still counts for the first 30 s
        expected = (float(old) * 30 + NEW_VALUES[entity_id] * 270) / 300
        assert rows[1]["mean"] == pytest.approx(expected, abs=0.01), entity_id
        assert rows[1]["max"] == max(float(old), NEW_VALUES[entity_id]), entity_id

    metadata = {
        m["statistic_id"]: m
        for m in await hass.async_add_executor_job(list_statistic_ids, hass)
    }
    for entity_id, (_s, unit, _dc) in OLD_STATES.items():
        meta = metadata[entity_id]
        assert meta["statistics_unit_of_measurement"] == unit
        assert meta["has_sum"] is False
        assert meta["mean_type"] == 1  # arithmetic mean, as before

    # New entities: the signal quality also gets statistics.
    assert "sensor.klimalogg_signal_quality" in metadata
    assert {k for k in metadata if k.startswith("binary_sensor")} == set()

    # Home Assistant reports no statistics problems (e.g. unit changes).
    issues = await hass.async_add_executor_job(validate_statistics, hass)
    assert not {k: v for k, v in issues.items() if k in ids or "klimalogg" in k}, issues
    assert set(EXISTING.values()) <= ids
