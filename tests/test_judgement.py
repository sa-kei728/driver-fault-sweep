"""Tests the judgement with records made by hand, without a bus, a device, or Zephyr."""

from __future__ import annotations

import dataclasses
import unittest

from driver_fault_sweep.judgement import LONGER_MS, Item, Verdict, judge_pair, judge_value
from driver_fault_sweep.normal import ValuePair
from driver_fault_sweep.program import (
    Checked,
    NormalCheck,
    Operated,
    Reading,
    Retried,
    Run,
    Scenario,
    Snapshot,
    ValueRun,
)
from driver_fault_sweep.sweep import Outcome, Pair

SCENARIO = Scenario("made up", "no device", expected_micro=2, restores_state=True, checked_micro=3)
BEFORE = Snapshot(1, 0)
BASELINE = Run(before=BEFORE, operated=Operated(0, 10, Snapshot(2, 7)), checked=Checked(0, 3))
GOOD = Run(before=BEFORE, operated=Operated(-1, 10, Snapshot(1, 0)), retried=Retried(0, 7), checked=Checked(0, 3))
PASSED, FAILED, NOT_JUDGED = Verdict.PASSED, Verdict.FAILED, Verdict.NOT_JUDGED


def verdicts(run: Run, outcome: Outcome = Outcome.FINISHED, scenario: Scenario = SCENARIO) -> list[Verdict]:
    """In the order of the items: error return, recovery, time, remaining value."""
    judged = judge_pair(scenario, BASELINE, Pair(scenario.name, 1, outcome, run, "how it ended\nand its output"))
    return [judged.judgements[item].verdict for item in Item if item in judged.judgements]


def operated(result: int = -1, longer: int = 0, value: int = 1) -> Run:
    return dataclasses.replace(GOOD, operated=Operated(result, 10 + longer, Snapshot(value, 0)))


class Judge(unittest.TestCase):
    # Covers: F03-13
    def test_each_item_passes_and_fails_without_a_bus(self) -> None:
        for name, run, expected in (
            ("all passed", GOOD, [PASSED, PASSED, PASSED, PASSED]),
            ("no error", operated(result=0), [FAILED, PASSED, PASSED, PASSED]),
            ("a positive result", operated(result=1), [FAILED, PASSED, PASSED, PASSED]),
            ("the check fails", dataclasses.replace(GOOD, checked=Checked(-1, 3)), [PASSED, FAILED, PASSED, PASSED]),
            ("an old value", dataclasses.replace(GOOD, checked=Checked(0, 2)), [PASSED, FAILED, PASSED, PASSED]),
            ("another state", dataclasses.replace(GOOD, retried=Retried(0, 6)), [PASSED, FAILED, PASSED, PASSED]),
            ("an error again", dataclasses.replace(GOOD, retried=Retried(-1, 7)), [PASSED, FAILED, PASSED, PASSED]),
            ("just in time", operated(longer=LONGER_MS), [PASSED, PASSED, PASSED, PASSED]),
            ("too late", operated(longer=LONGER_MS + 1), [PASSED, PASSED, FAILED, PASSED]),
            ("the new value", operated(value=2), [PASSED, PASSED, PASSED, PASSED]),
            ("neither value", operated(value=4), [PASSED, PASSED, PASSED, FAILED]),
        ):
            with self.subTest(name):
                self.assertEqual(verdicts(run), expected)

    def test_the_state_counts_only_when_the_operation_restores_it(self) -> None:
        reading = dataclasses.replace(SCENARIO, restores_state=False)
        self.assertEqual(
            verdicts(dataclasses.replace(GOOD, retried=None), scenario=reading), [PASSED, PASSED, PASSED, PASSED]
        )

    def test_a_run_that_ended_early_is_judged_by_what_was_over(self) -> None:
        for name, run, outcome, expected in (
            ("killed in the operation", Run(before=BEFORE), Outcome.KILLED, [FAILED, FAILED, FAILED, NOT_JUDGED]),
            ("crashed in the operation", Run(before=BEFORE), Outcome.CRASHED, [FAILED, FAILED, NOT_JUDGED, NOT_JUDGED]),
            (
                "killed in the check",
                Run(before=BEFORE, operated=GOOD.operated),
                Outcome.KILLED,
                [PASSED, FAILED, FAILED, PASSED],
            ),
            (
                "crashed in the check",
                Run(before=BEFORE, operated=GOOD.operated),
                Outcome.CRASHED,
                [PASSED, FAILED, PASSED, PASSED],
            ),
        ):
            with self.subTest(name):
                self.assertEqual(verdicts(run, outcome), expected)

    def test_a_transfer_that_never_came_is_not_judged(self) -> None:
        self.assertEqual(verdicts(GOOD, Outcome.NOT_FAILED), [])


class JudgeValue(unittest.TestCase):
    STEP, VALUE = 62_500, -10_500_000

    def verdict(self, read: Reading | None, outcome: Outcome = Outcome.FINISHED) -> Verdict | None:
        check = NormalCheck("made up", "no device", self.STEP, (self.VALUE,))
        pair = ValuePair(check.name, 1, self.VALUE, outcome, ValueRun(self.VALUE, read), "how it ended")
        judgement = judge_value(check, pair).judgement
        return judgement.verdict if judgement else None

    # Covers: F03-23
    def test_one_step_is_no_difference(self) -> None:
        for steps, expected in ((0, PASSED), (1, PASSED), (-1, PASSED), (2, FAILED), (-2, FAILED)):
            with self.subTest(steps=steps):
                self.assertIs(self.verdict(Reading(0, self.VALUE + steps * self.STEP)), expected)

    def test_a_result_that_is_not_0_fails_also_with_the_right_value(self) -> None:
        for result in (-5, 1):
            with self.subTest(result=result):
                self.assertIs(self.verdict(Reading(result, self.VALUE)), FAILED)

    def test_a_reading_that_never_returned_fails(self) -> None:
        for outcome in (Outcome.KILLED, Outcome.CRASHED):
            with self.subTest(outcome=outcome):
                self.assertIs(self.verdict(None, outcome), FAILED)

    def test_a_value_that_the_emulator_did_not_take_is_not_judged(self) -> None:
        self.assertIsNone(self.verdict(None, Outcome.NOT_SET))


if __name__ == "__main__":
    unittest.main()
