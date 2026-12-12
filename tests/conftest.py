"""Fixtures: a fake kloggpro driver, so no USB hardware is needed."""

from datetime import datetime
import sys
import time
import types
from unittest.mock import patch

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


def make_values(**overrides):
    values = {"timestamp": int(time.time()), "SignalQuality": 100}
    for ch in range(9):
        values[f"Temp{ch}"] = 81.1
        values[f"Temp{ch}Max"] = 81.1
        values[f"Temp{ch}Min"] = 81.1
        values[f"Temp{ch}MaxDT"] = None
        values[f"Temp{ch}MinDT"] = None
        values[f"Humidity{ch}"] = 110.0
        values[f"Humidity{ch}Max"] = 110.0
        values[f"Humidity{ch}Min"] = 110.0
        values[f"Humidity{ch}MaxDT"] = None
        values[f"Humidity{ch}MinDT"] = None
    for ch, (t, h) in {0: (23.1000002, 56), 1: (12.3, 59), 2: (22.6, 54), 3: (21.3, 36)}.items():
        values[f"Temp{ch}"] = t
        values[f"Temp{ch}Max"] = t + 5
        values[f"Temp{ch}Min"] = t - 5
        values[f"Temp{ch}MaxDT"] = datetime(2026, 8, 7, 17, 51)
        values[f"Temp{ch}MinDT"] = datetime(2026, 11, 25, 7, 22)
        values[f"Humidity{ch}"] = float(h)
        values[f"Humidity{ch}Max"] = float(h + 10)
        values[f"Humidity{ch}Min"] = float(h - 10)
        values[f"Humidity{ch}MaxDT"] = datetime(2026, 8, 1, 9, 13)
        values[f"Humidity{ch}MinDT"] = datetime(2026, 11, 1, 17, 3)
    # Channel 2 battery low (bit 1 of byte 0)
    values["AlarmData"] = bytes([0b0000_0010, 0x00] + [0] * 10)
    values.update(overrides)
    return values


class FakeCurrent:
    def __init__(self, values):
        self.values = values


def startup_values():
    """What the real driver holds before the first data (incl. its key bug)."""
    values = {"timestamp": None, "SignalQuality": None}
    for i in range(9):
        values[f"Temp{i}"] = 81.1
        values[f"Temp{i}Max"] = 81.1
        values["Temp%dMaxDT"] = None
        values[f"Temp{i}Min"] = 81.1
        values["Temp%dMinDT"] = None
        values[f"Humidity{i}"] = 110.0
        values[f"Humidity{i}Max"] = 110.0
        values["Humidity%dMaxDT"] = None
        values[f"Humidity{i}Min"] = 110.0
        values["Humidity%dMinDT"] = None
    return values


class FakeService:
    def __init__(self, values):
        self.current = FakeCurrent(values)
        self.transceiver_present = True


class FakeDriver:
    instances = []
    fail_open = False

    def __init__(self):
        if FakeDriver.fail_open:
            raise NameError("Unable to find transceiver on USB")
        self._service = FakeService(make_values())
        self.shutdown_calls = 0
        self.cleared = False
        FakeDriver.instances.append(self)

    def clear_wait_at_start(self):
        self.cleared = True

    def shutDown(self):
        self.shutdown_calls += 1
        self._service = None

    def transceiver_is_present(self):
        return self._service.transceiver_present

    def transceiver_is_paired(self):
        return True

    def get_transceiver_id(self):
        return 678

    def get_last_contact(self):
        return int(time.time())

    def set_values(self, values):
        self._service.current = FakeCurrent(values)


@pytest.fixture
def fake_driver():
    FakeDriver.instances = []
    FakeDriver.fail_open = False
    klimalogg = types.ModuleType("kloggpro.klimalogg")
    klimalogg.KlimaLoggDriver = FakeDriver
    pkg = types.ModuleType("kloggpro")
    pkg.klimalogg = klimalogg
    with patch.dict(sys.modules, {"kloggpro": pkg, "kloggpro.klimalogg": klimalogg}):
        yield FakeDriver
