"""Tests which devices can be tried, without Zephyr."""

import tempfile
import unittest
from pathlib import Path

from driver_fault_sweep.devices import DEVICETREE, Device, DeviceError, check, devices
from driver_fault_sweep.program import Listing, Scenario

SCENARIO = Scenario("one", "sensor@48", 2, False, 3)
SENSOR, OTHER = Device("sensor@48", 0x48), Device("other@50", 0x50)


def listing(*scenarios: Scenario) -> Listing:
    return Listing("1.2.3", "a board", "zero", scenarios)


class Check(unittest.TestCase):
    def test_a_device_without_a_scenario_is_no_problem(self) -> None:
        check((SENSOR, OTHER), listing(SCENARIO))

    def test_nothing_to_try_has_a_reason(self) -> None:
        for name, found, listed, expected in (
            ("no device", (), listing(), "there is no I2C device"),
            ("no scenario", (SENSOR, OTHER), listing(), "none of the devices has a scenario: other@50, sensor@48"),
            ("another devicetree", (OTHER,), listing(SCENARIO), "uses sensor@48, which the devicetree does not have"),
        ):
            with self.subTest(name), self.assertRaisesRegex(DeviceError, expected):
                check(found, listed)


class Devices(unittest.TestCase):
    # Covers: F05-3
    def test_a_build_that_cannot_be_read_has_a_reason(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            build = Path(name)
            program = build / "zephyr" / "zephyr.exe"
            program.parent.mkdir()
            with self.assertRaisesRegex(DeviceError, f"{DEVICETREE} cannot be read: FileNotFoundError"):
                devices(program)
            (program.parent / DEVICETREE).touch()
            cache = build / "CMakeCache.txt"
            cache.write_text("SOMETHING:PATH=/else\n", encoding="utf-8")
            with self.assertRaisesRegex(DeviceError, "does not name the folder of Zephyr"):
                devices(program)
            cache.write_text(f"ZEPHYR_BASE:PATH={build.as_posix()}/no/zephyr\n", encoding="utf-8")
            with self.assertRaisesRegex(DeviceError, f"{DEVICETREE} cannot be read: FileNotFoundError.*dtlib"):
                devices(program)


if __name__ == "__main__":
    unittest.main()
