"""Tests the table, the JSON, and the exit code with records made by hand, without Zephyr."""

import dataclasses
import json
import unittest
from itertools import product
from pathlib import Path

from driver_fault_sweep.devices import Device
from driver_fault_sweep.failure_lists import Listed
from driver_fault_sweep.judgement import Item, Judged, JudgedValue, Judgement, Verdict, judge, judge_values
from driver_fault_sweep.normal import ValuePair
from driver_fault_sweep.program import (
    Checked,
    Content,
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
from driver_fault_sweep.record import FORMAT, as_json
from driver_fault_sweep.report import (
    EXIT_FAILED,
    EXIT_NOT_TESTED,
    EXIT_PASSED,
    Report,
    exit_code,
    table,
)
from driver_fault_sweep.sweep import Outcome, Pair, Result, Status
from driver_fault_sweep.trials import Trial

ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = tuple(Scenario(name, f"device of {name}", 2, False, 3) for name in ("one", "two"))
CHECKS = (NormalCheck("check", "device of one", 1, (5_500_000,)),)
LISTING = Listing("1.2.3", "a board", "zero", SCENARIOS, CHECKS)
DEVICES = (Device("device of one", 0x48), Device("device of two", 0x49), Device("another", 0x05))
BASELINE = Run(operated=Operated(0, 0, Snapshot(2)), checked=Checked(0, Snapshot(3)))
FAILED_TRANSFER = Transfer(1, 0x48, "read", 0, 2, -5)


def pair(result: int, outcome: Outcome = Outcome.FINISHED, number: int = 1) -> Pair:
    run = Run(Snapshot(1), (FAILED_TRANSFER,), Operated(result, 0, Snapshot(2)), None, Checked(0, Snapshot(3)))
    return Pair("one", number, outcome, run, "how it ended\nits output")


PASSED, FAILED, TEST_ERROR = pair(-5), pair(0, number=2), pair(0, Outcome.NOT_FAILED, 3)
KILLED = Pair("one", 1, Outcome.KILLED, Run(transfers=(FAILED_TRANSFER,)), "It was killed\nits output")
NOT_READY = Result("two", Status.NOT_READY, None, reason="not right\nits output")
NOT_TRIED = Result("two", Status.NOT_TRIED, None, reason="check failed\nnot right\nits output")
NOTHING_TO_FAIL = Result("two", Status.NOTHING_TO_FAIL, BASELINE)


def value(result: int, outcome: Outcome = Outcome.FINISHED, number: int = 1) -> ValuePair:
    run = ValueRun() if outcome is Outcome.NOT_SET else ValueRun(Content(5_500_000), Reading(result, 5_500_000))
    return ValuePair("check", number, 5_500_000, outcome, run, "how it ended\nits output")


def trial(*results: Result, values: tuple[ValuePair, ...] = (), build: str = "zero") -> Trial:
    return Trial(build, results, judge(SCENARIOS, results), judge_values(CHECKS, values))


def report(*results: Result, values: tuple[ValuePair, ...] = ()) -> Report:
    return Report(LISTING, DEVICES, (trial(*results, values=values),))


def in_both(zero: Trial, pattern: Trial) -> Report:
    return Report(LISTING, DEVICES, (zero, pattern))


def swept(*pairs: Pair) -> Result:
    return Result("one", Status.SWEPT, BASELINE, pairs)


class ExitCode(unittest.TestCase):
    # Covers: F04-3
    def test_what_could_not_be_tested_counts_more_than_what_failed(self) -> None:
        for name, results, expected in (
            ("all passed", [swept(PASSED, pair(-5, number=2))], EXIT_PASSED),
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
            ("a value failed", [swept(PASSED)], (value(0), value(-5, number=2)), EXIT_FAILED),
            ("a value was not set", [swept(FAILED)], (not_set,), EXIT_NOT_TESTED),
            ("not ready, and a value passed", [NOT_READY], (value(0),), EXIT_NOT_TESTED),
        ):
            with self.subTest(name):
                self.assertEqual(exit_code(report(*results, values=values)), expected)

    # Covers: F04-10
    def test_a_scenario_that_was_not_tried_counts_as_the_check_that_failed(self) -> None:
        third = dataclasses.replace(NOT_READY, scenario="one")
        for name, results, expected in (
            ("all tried that can be", [swept(PASSED), NOT_TRIED], EXIT_FAILED),
            ("another one not ready", [third, NOT_TRIED], EXIT_NOT_TESTED),
        ):
            with self.subTest(name):
                self.assertEqual(exit_code(report(*results, values=(value(-5),))), expected)

    # Covers: F02-9
    def test_the_worst_of_the_builds_counts(self) -> None:
        passed = trial(swept(PASSED), values=(value(0),))
        for name, other, expected in (
            ("passed", trial(swept(PASSED), values=(value(0),)), EXIT_PASSED),
            ("a pair failed", trial(swept(pair(0)), values=(value(0),)), EXIT_FAILED),
            ("a value failed", trial(swept(PASSED), values=(value(-5),)), EXIT_FAILED),
            ("not ready", trial(NOT_READY), EXIT_NOT_TESTED),
        ):
            other = dataclasses.replace(other, uninitialized="pattern")
            with self.subTest(name):
                self.assertEqual(exit_code(in_both(passed, other)), expected)


# What can come out of one build: the judgements of a pair, of a normal check, and the status of another scenario.
# None is a pair whose transfer did not fail, or a value that the device did not take.
JUDGEMENTS = (None, *product(Verdict, repeat=len(Item)))
SAME_JUDGEMENTS = (None, *((verdict,) * len(Item) for verdict in Verdict))
VALUES = (Verdict.PASSED, Verdict.FAILED, None)
STATUSES = tuple(Status)
Build = tuple["tuple[Verdict, ...] | None", "Verdict | None", Status]


def built(name: str, build: Build) -> Trial:
    verdicts, of_value, status = build
    judgements = dict(zip(Item, (Judgement(verdict, "why") for verdict in verdicts or ())))
    judged_value = JudgedValue(value(0), Judgement(of_value, "why") if of_value else None)
    return Trial(name, (Result("two", status, None),), (Judged(PASSED, judgements),), (judged_value,))


def expected_code(*builds: Build) -> int:
    """The rule of docs/interfaces/command.md in other words than the tool has it."""
    if any(verdicts is None or of_value is None or status is Status.NOT_READY for verdicts, of_value, status in builds):
        return EXIT_NOT_TESTED
    good = all(
        {*(verdicts or ()), of_value} <= {Verdict.PASSED, Verdict.EXEMPT} and status is not Status.NOT_TRIED
        for verdicts, of_value, status in builds
    )
    return EXIT_PASSED if good else EXIT_FAILED


class AllCombinations(unittest.TestCase):
    """Nothing that failed or was not tested may end with the code of a success."""

    def check(self, *builds: Build, known: "tuple[Listed, ...] | None" = None, expected: int) -> None:
        trials = tuple(built(name, build) for name, build in zip(("zero", "pattern"), builds))
        found = exit_code(Report(LISTING, DEVICES, trials, known=known))
        # No subTest for each: there are thousands of them, and this is much faster.
        self.assertEqual(found, expected, f"{builds}, known: {known}")

    # Covers: F04-3
    def test_one_build(self) -> None:
        for build in product(JUDGEMENTS, VALUES, STATUSES):
            self.check(build, expected=expected_code(build))

    # Covers: F04-3
    def test_the_judgements_of_two_builds(self) -> None:
        for builds in product(JUDGEMENTS, repeat=2):
            both = [(verdicts, Verdict.PASSED, Status.SWEPT) for verdicts in builds]
            self.check(*both, expected=expected_code(*both))

    # Covers: F04-3
    def test_two_builds(self) -> None:
        for builds in product(product(SAME_JUDGEMENTS, VALUES, STATUSES), repeat=2):
            self.check(*builds, expected=expected_code(*builds))

    # Covers: F06-4
    def test_a_list_of_known_problems_allows_exactly_its_failures(self) -> None:
        for verdicts, listed in product(product(Verdict, repeat=len(Item)), product((True, False), repeat=len(Item))):
            known = tuple(Listed("one", 1, "", item, "why") for item, there in zip(Item, listed) if there)
            failed = [verdict is Verdict.FAILED for verdict in verdicts]
            # What was not judged belongs to a failure of the pair. Without one, nothing in the list explains it.
            explained = any(failed) or Verdict.NOT_JUDGED not in verdicts
            good = failed == list(listed) and explained
            build = (verdicts, Verdict.PASSED, Status.SWEPT)
            self.check(build, known=known, expected=EXIT_PASSED if good else EXIT_FAILED)

    # Covers: F06-4
    def test_a_known_problem_of_one_build_explains_nothing_in_the_other(self) -> None:
        # Two of the items are enough here. The test above has all four.
        some = [(*verdicts, Verdict.PASSED, Verdict.PASSED) for verdicts in product(Verdict, repeat=2)]
        for zero, pattern, *listed in product(some, some, (True, False), (True, False)):
            known = tuple(Listed("one", 1, "", item, "why") for item, there in zip(Item, listed) if there)
            failed = [Verdict.FAILED in verdicts for verdicts in list(zip(zero, pattern))[:2]]
            explained = all(Verdict.FAILED in one or Verdict.NOT_JUDGED not in one for one in (zero, pattern))
            both = [(verdicts, Verdict.PASSED, Status.SWEPT) for verdicts in (zero, pattern)]
            self.check(*both, known=known, expected=EXIT_PASSED if failed == listed and explained else EXIT_FAILED)

    # Covers: F06-4
    def test_a_list_of_known_problems_hides_nothing_else(self) -> None:
        known = (Listed("one", 1, "", Item.TIME, "why"),)
        listed = (Verdict.PASSED, Verdict.PASSED, Verdict.FAILED, Verdict.PASSED)
        for verdicts, of_value, status in product((listed, None), VALUES, STATUSES):
            # Without the listed failure, the rule is the same as without a list.
            same = (verdicts and SAME_JUDGEMENTS[1], of_value, status)
            self.check((verdicts, of_value, status), known=known, expected=expected_code(same))


class Table(unittest.TestCase):
    # Covers: F04-6
    def test_a_row_names_the_build_in_which_it_failed(self) -> None:
        shown = table(in_both(trial(swept(PASSED)), trial(swept(pair(0)), build="pattern")))
        self.assertRegex(shown, r"\none +1 .* zero: -5, pattern: 0 +FAILED .* - +pattern +The operation returned 0")
        self.assertIn("Pairs with a failed transfer: 1, of which 0 passed, 1 failed", shown)

    def test_what_was_not_tested_is_in_the_table_with_its_reason(self) -> None:
        lines = table(report(swept(PASSED, TEST_ERROR), NOT_READY)).splitlines()
        self.assertRegex(lines[9], r"^one +3 +TEST ERROR .* how it ended$")
        self.assertRegex(lines[10], r"^two +- +NOT READY .* not right$")
        summary = "Pairs with a failed transfer: 2, of which 1 passed, 0 failed, 1 test errors. Scenarios not ready: 1"
        self.assertEqual(lines[-2], f"{summary}, not tried: 0")

    # Covers: F02-11
    def test_what_the_driver_kept_from_a_try_names_the_check_that_failed(self) -> None:
        lines = table(report(swept(PASSED), NOT_TRIED, values=(value(-5),))).splitlines()
        self.assertRegex(lines[9], r"^two +- +NOT TRIED .* zero +check failed$")
        self.assertIn("Scenarios not ready: 0, not tried: 1", lines[-2])

    def test_the_values_of_a_normal_check(self) -> None:
        shown = table(report(values=(value(0), value(-5, number=2), value(0, Outcome.NOT_SET, 3))))
        for row in (
            r"check +- +none, value 5\.5 +0 +- +- +- +- +passed +-",
            r"check +- +none, value 5\.5 +-5 +- +- +- +- +FAILED +zero +Without a fault, the driver returned -5",
            r"check +- +none, value 5\.5 +- +- +- +- +- +NOT READY +zero +how it ended",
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
        self.assertEqual(
            table(report(swept(PASSED))).splitlines()[0],
            "device of one on a board, Zephyr 1.2.3, uninitialized variables: zero",
        )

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
    def test_the_number_of_the_format_comes_first_and_is_the_documented_one(self) -> None:
        self.assertEqual(next(iter(as_json(report(swept(PASSED))).items())), ("format", FORMAT))
        for folder in ("docs", "docs/ja"):
            with self.subTest(folder=folder):
                text = (ROOT / folder / "interfaces" / "command.md").read_text(encoding="utf-8")
                [row] = [line for line in text.splitlines() if line.startswith("| `format` |")]
                self.assertIn(f" `{FORMAT}`", row)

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
            "builds": [
                {
                    "uninitialized": "zero",
                    "status": "not ready",
                    "reason": "not right\nits output",
                    "baseline": None,
                }
            ],
            "pairs": [],
        }
        self.assertEqual(found, [expected])

    # Covers: F04-6
    def test_a_pair_names_the_builds_that_did_not_pass(self) -> None:
        [scenario] = as_json(in_both(trial(swept(PASSED)), trial(swept(pair(0)), build="pattern")))["scenarios"]
        [found] = scenario["pairs"]
        self.assertEqual((found["verdict"], found["failed_in"]), ("failed", ["pattern"]))
        self.assertEqual([build["verdict"] for build in found["builds"]], ["passed", "failed"])


if __name__ == "__main__":
    unittest.main()
