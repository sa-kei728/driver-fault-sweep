"""Tests the table, the JSON, and the exit code with records made by hand, without Zephyr."""

import json
import unittest

from driver_fault_sweep.devices import Device
from driver_fault_sweep.judgement import judge, judge_values
from driver_fault_sweep.normal import ValuePair
from driver_fault_sweep.program import (
    Checked,
    Listing,
    NormalCheck,
    Operated,
    Reading,
    Run,
    Scenario,
    Snapshot,
    Transfer,
    ValueRun,
    describe,
)
from driver_fault_sweep.report import (
    EXIT_FAILED,
    EXIT_NOT_TESTED,
    EXIT_PASSED,
    Report,
    as_json,
    exit_code,
    table,
)
from driver_fault_sweep.sweep import Outcome, Pair, Result, Status

SCENARIOS = tuple(Scenario(name, f"device of {name}", 2, False, 3) for name in ("one", "two"))
CHECKS = (NormalCheck("check", "device of one", 1, (5_500_000,)),)
LISTING = Listing("1.2.3", "a board", SCENARIOS, CHECKS)
DEVICES = (Device("device of one", 0x48), Device("device of two", 0x49), Device("another", 0x05))
BASELINE = Run(operated=Operated(0, 0, Snapshot(2, 0)), checked=Checked(0, 3))
FAILED_TRANSFER = Transfer(1, 0x48, "read", 0, 2, -5)


def pair(result: int, outcome: Outcome = Outcome.FINISHED) -> Pair:
    run = Run(Snapshot(1, 0), (FAILED_TRANSFER,), Operated(result, 0, Snapshot(2, 0)), None, Checked(0, 3))
    return Pair("one", 1, outcome, run, "how it ended\nits output")


PASSED, FAILED, TEST_ERROR = pair(-5), pair(0), pair(0, Outcome.NOT_FAILED)
KILLED = Pair("one", 1, Outcome.KILLED, Run(transfers=(FAILED_TRANSFER,)), "It was killed\nits output")
NOT_READY = Result("two", Status.NOT_READY, None, reason="not right\nits output")
NOTHING_TO_FAIL = Result("two", Status.NOTHING_TO_FAIL, BASELINE)


def value(result: int, outcome: Outcome = Outcome.FINISHED) -> ValuePair:
    run = ValueRun() if outcome is Outcome.NOT_SET else ValueRun(5_500_000, Reading(result, 5_500_000))
    return ValuePair("check", 1, 5_500_000, outcome, run, "how it ended\nits output")


def report(*results: Result, values: tuple[ValuePair, ...] = ()) -> Report:
    return Report(LISTING, DEVICES, results, judge(SCENARIOS, results), values=judge_values(CHECKS, values))


def swept(*pairs: Pair) -> Result:
    return Result("one", Status.SWEPT, BASELINE, pairs)


class ExitCode(unittest.TestCase):
    # Covers: F04-3
    def test_what_could_not_be_tested_counts_more_than_what_failed(self) -> None:
        for name, results, expected in (
            ("all passed", [swept(PASSED, PASSED)], EXIT_PASSED),
            ("all passed, and nothing to fail", [swept(PASSED), NOTHING_TO_FAIL], EXIT_PASSED),
            ("one failed", [swept(PASSED, FAILED)], EXIT_FAILED),
            ("not ready", [swept(PASSED), NOT_READY], EXIT_NOT_TESTED),
            ("failed and not ready", [swept(FAILED), NOT_READY], EXIT_NOT_TESTED),
            ("failed and a test error", [swept(FAILED, TEST_ERROR)], EXIT_NOT_TESTED),
            ("only nothing to fail", [NOTHING_TO_FAIL], EXIT_NOT_TESTED),
            ("nothing at all", [], EXIT_NOT_TESTED),
        ):
            with self.subTest(name):
                self.assertEqual(exit_code(report(*results)), expected)

    def test_a_normal_check_counts_like_a_pair(self) -> None:
        not_set = value(0, Outcome.NOT_SET)
        for name, results, values, expected in (
            ("only a value that passed", [], (value(0),), EXIT_PASSED),
            ("a value failed", [swept(PASSED)], (value(0), value(-5)), EXIT_FAILED),
            ("a value was not set", [swept(FAILED)], (not_set,), EXIT_NOT_TESTED),
            ("not ready, and a value passed", [NOT_READY], (value(0),), EXIT_NOT_TESTED),
        ):
            with self.subTest(name):
                self.assertEqual(exit_code(report(*results, values=values)), expected)


class Table(unittest.TestCase):
    def test_what_was_not_tested_is_in_the_table_with_its_reason(self) -> None:
        lines = table(report(swept(PASSED, TEST_ERROR), NOT_READY)).splitlines()
        self.assertRegex(lines[9], r"^one +1 +TEST ERROR .* how it ended$")
        self.assertRegex(lines[10], r"^two +- +NOT READY .* not right$")
        summary = "Pairs with a failed transfer: 2, of which 1 passed, 0 failed, 1 test errors. Scenarios not ready: 1"
        self.assertEqual(lines[-2], summary)

    def test_the_values_of_a_normal_check(self) -> None:
        shown = table(report(values=(value(0), value(-5), value(0, Outcome.NOT_SET))))
        for row in (
            r"check +- +none, value 5\.5 +0 +- +- +- +- +passed",
            r"check +- +none, value 5\.5 +-5 +- +- +- +- +FAILED +Without a fault, the reading returned -5",
            r"check +- +none, value 5\.5 +- +- +- +- +- +NOT READY +how it ended",
        ):
            self.assertRegex(shown, f"\n{row}\n")
        self.assertEqual(shown.splitlines()[-1], "Pairs of normal checks: 3, of which 1 passed, 1 failed, 1 not ready")

    def test_a_part_counts_once_and_its_two_kinds_apart(self) -> None:
        self.assertRegex(
            table(report(swept(PASSED, FAILED), values=(value(0),))), r"\ndevice of one +1 of 2 passed +1 of 1 passed\n"
        )

    def test_nothing_to_fail_is_no_pair(self) -> None:
        lines = table(report(swept(PASSED), NOTHING_TO_FAIL)).splitlines()
        self.assertRegex(lines[9], r"^two +- +nothing to fail")
        self.assertIn("Pairs with a failed transfer: 1, of which 1 passed", lines[-2])

    def test_how_the_program_ended_is_there_once(self) -> None:
        self.assertEqual(table(report(swept(KILLED))).count("It was killed"), 1)

    def test_only_the_devices_that_were_tried_are_in_the_title(self) -> None:
        self.assertEqual(table(report(swept(PASSED))).splitlines()[0], "device of one on a board, Zephyr 1.2.3")

    def test_all_devices_are_listed_also_when_only_one_was_tried(self) -> None:
        lines = table(report(swept(PASSED))).splitlines()[3:6]
        self.assertEqual(
            [line.split(maxsplit=3)[-1] for line in lines[:2]],
            ["0x48     one            check", "0x49     two            -"],
        )
        self.assertRegex(lines[2], "^another +0x05 +not supported +-$")

    def test_a_transfer_without_a_first_byte(self) -> None:
        self.assertEqual(describe(Transfer(1, 0x48, "read", None, 1, 0)), "0x48 read 1 byte")
        self.assertEqual(describe(FAILED_TRANSFER), "0x48 read 2 bytes, first byte 0x00")


class Json(unittest.TestCase):
    def test_a_device_without_a_scenario(self) -> None:
        found = as_json(report(swept(PASSED)))["devices"]
        self.assertEqual(
            found[0], {"name": "device of one", "address": 0x48, "scenarios": ["one"], "normal_checks": ["check"]}
        )
        self.assertEqual(found[2], {"name": "another", "address": 0x05, "scenarios": [], "normal_checks": []})

    def test_a_scenario_without_a_baseline_keeps_the_whole_reason(self) -> None:
        found = json.loads(json.dumps(as_json(report(NOT_READY))))["scenarios"]
        expected: dict[str, object] = {
            "name": "two",
            "device": "device of two",
            "status": "not ready",
            "baseline": None,
            "pairs": [],
        }
        self.assertEqual(found, [{**expected, "reason": "not right\nits output"}])


if __name__ == "__main__":
    unittest.main()
