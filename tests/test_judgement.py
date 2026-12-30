"""Tests the judgement with records made by hand, without a bus, a device, or Zephyr."""

from __future__ import annotations

import dataclasses
import unittest

from driver_fault_sweep.judgement import LONGER_MS, Item, Verdict, judge_pair, judge_value
from driver_fault_sweep.normal import ValuePair
from driver_fault_sweep.program import (
    Area,
    Checked,
    Content,
    NormalCheck,
    Operated,
    Reading,
    Retried,
    Run,
    Scenario,
    Snapshot,
    Span,
    State,
    ValueRun,
)
from driver_fault_sweep.sweep import Outcome, Pair


def state(*data: int) -> State:
    """Two bytes next to each other, or only the first."""
    return (Area(1, bytes(data).hex()),)


SCENARIO = Scenario("made up", "no device", expected_micro=2, restores_state=True, checked_micro=3)
BEFORE = Snapshot(1, state(0))
BASELINE = Run(before=BEFORE, operated=Operated(0, 10, Snapshot(2, state(7))), checked=Checked(0, Snapshot(3)))
GOOD = Run(
    before=BEFORE,
    operated=Operated(-1, 10, BEFORE),
    retried=Retried(0, state(7)),
    checked=Checked(0, Snapshot(3)),
)
# An operation that writes 2 bytes, and a check that has to get an error. No value belongs to it.
MEMORY = Scenario("a memory", "no device", None, True, None, expected_state=state(5, 6), checked_result=-5)
OLD, NEW = Snapshot(None, state(1, 2)), Snapshot(None, state(5, 6))
WRITTEN = Run(before=OLD, operated=Operated(0, 10, NEW), checked=Checked(-5, NEW))
PASSED, FAILED, NOT_JUDGED = Verdict.PASSED, Verdict.FAILED, Verdict.NOT_JUDGED


def verdicts(run: Run, outcome: Outcome = Outcome.FINISHED, scenario: Scenario = SCENARIO) -> list[Verdict]:
    """In the order of the items: error return, recovery, time, remaining value."""
    judged = judge_pair(scenario, BASELINE, Pair(scenario.name, 1, outcome, run, "how it ended\nand its output"))
    return [judged.judgements[item].verdict for item in Item if item in judged.judgements]


def operated(result: int = -1, longer: int = 0, value: int = 1) -> Run:
    return dataclasses.replace(GOOD, operated=Operated(result, 10 + longer, Snapshot(value, state(0))))


class Judge(unittest.TestCase):
    # Covers: F03-13
    def test_each_item_passes_and_fails_without_a_bus(self) -> None:
        for name, run, expected in (
            ("all passed", GOOD, [PASSED, PASSED, PASSED, PASSED]),
            ("no error", operated(result=0), [FAILED, PASSED, PASSED, PASSED]),
            ("a positive result", operated(result=1), [FAILED, PASSED, PASSED, PASSED]),
            (
                "the check fails",
                dataclasses.replace(GOOD, checked=Checked(-1, Snapshot(3))),
                [PASSED, FAILED, PASSED, PASSED],
            ),
            (
                "an old value",
                dataclasses.replace(GOOD, checked=Checked(0, Snapshot(2))),
                [PASSED, FAILED, PASSED, PASSED],
            ),
            (
                "another state",
                dataclasses.replace(GOOD, retried=Retried(0, state(6))),
                [PASSED, FAILED, PASSED, PASSED],
            ),
            (
                "an error again",
                dataclasses.replace(GOOD, retried=Retried(-1, state(7))),
                [PASSED, FAILED, PASSED, PASSED],
            ),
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

    # Covers: F03-18
    def test_each_byte_of_a_memory_may_be_old_or_new(self) -> None:
        for name, left, expected in (
            ("nothing written", state(1, 2), PASSED),
            ("one byte written", state(5, 2), PASSED),
            ("all written", state(5, 6), PASSED),
            ("a byte that is neither", state(5, 9), FAILED),
            ("a byte at the place of the other", state(2, 1), FAILED),
        ):
            with self.subTest(name):
                run = dataclasses.replace(
                    WRITTEN, operated=Operated(-5, 10, Snapshot(None, left)), retried=Retried(0, state(5, 6))
                )
                judged = judge_pair(MEMORY, WRITTEN, Pair(MEMORY.name, 1, Outcome.FINISHED, run))
                self.assertIs(judged.judgements[Item.REMAINING_VALUE].verdict, expected)

    # Covers: F03-19
    def test_a_memory_recovers_only_with_the_same_bytes_and_the_same_result(self) -> None:
        for name, retried, checked, expected in (
            ("all right", state(5, 6), Checked(-5, NEW), PASSED),
            ("a byte not written again", state(5, 2), Checked(-5, NEW), FAILED),
            ("no error in the check", state(5, 6), Checked(0, NEW), FAILED),
            ("another byte after the check", state(5, 6), Checked(-5, OLD), FAILED),
        ):
            with self.subTest(name):
                run = Run(OLD, (), Operated(-5, 10, OLD), Retried(0, retried), checked)
                judged = judge_pair(MEMORY, WRITTEN, Pair(MEMORY.name, 1, Outcome.FINISHED, run))
                self.assertIs(judged.judgements[Item.RECOVERY].verdict, expected)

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
        pair = ValuePair(check.name, 1, self.VALUE, outcome, ValueRun(Content(self.VALUE), read), "how it ended")
        judgement = judge_value(check, pair).judgement
        return judgement.verdict if judgement else None

    # Covers: F03-23
    def test_one_step_is_no_difference(self) -> None:
        for steps, expected in ((0, PASSED), (1, PASSED), (-1, PASSED), (2, FAILED), (-2, FAILED)):
            with self.subTest(steps=steps):
                self.assertIs(self.verdict(Reading(0, self.VALUE + steps * self.STEP)), expected)

    def test_each_byte_has_to_be_the_same(self) -> None:
        check = NormalCheck("made up", "no device", 0, (), (Span(62, 2),))
        for read, reason in (("0a0b", ""), ("0a0c", "0x0c at the offset 63, not 0x0b"), ("0a", "at the offset 63")):
            with self.subTest(read=read):
                run = ValueRun(Content(None, "0a0b"), Reading(0, None, read))
                pair = ValuePair(check.name, 1, None, Outcome.FINISHED, run, span=check.ranges[0])
                judgement = judge_value(check, pair).judgement
                assert judgement is not None
                self.assertIs(judgement.verdict, FAILED if reason else PASSED)
                self.assertIn(reason, judgement.reason)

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
