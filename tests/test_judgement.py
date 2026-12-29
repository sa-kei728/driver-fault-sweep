"""Tests the judgement with records made by hand, without a bus, a device, or Zephyr."""

import dataclasses
import unittest

from driver_fault_sweep.judgement import LONGER_MS, Item, Verdict, judge_pair
from driver_fault_sweep.program import Checked, Operated, Retried, Run, Scenario, Snapshot
from driver_fault_sweep.sweep import Outcome, Pair

SCENARIO = Scenario("made up", "no device", expected_micro=2, restores_state=True, checked_micro=3)
BASELINE = Run(operated=Operated(0, 10, Snapshot(2, 7)), checked=Checked(0, 3))
GOOD = Run(operated=Operated(-1, 10, Snapshot(1, 0)), retried=Retried(0, 7), checked=Checked(0, 3))
PASSED, FAILED, NOT_JUDGED = Verdict.PASSED, Verdict.FAILED, Verdict.NOT_JUDGED


def verdicts(run: Run, outcome: Outcome = Outcome.FINISHED, scenario: Scenario = SCENARIO) -> list[Verdict]:
    """In the order of the items: error return, recovery, time."""
    judged = judge_pair(scenario, BASELINE, Pair(scenario.name, 1, outcome, run, "how it ended\nand its output"))
    return [judged.judgements[item].verdict for item in Item if item in judged.judgements]


def operated(result: int = -1, longer: int = 0, value: int = 1) -> Run:
    return dataclasses.replace(GOOD, operated=Operated(result, 10 + longer, Snapshot(value, 0)))


class Judge(unittest.TestCase):
    # Covers: F03-13
    def test_each_item_passes_and_fails_without_a_bus(self) -> None:
        for name, run, expected in (
            ("all passed", GOOD, [PASSED, PASSED, PASSED]),
            ("no error", operated(result=0), [FAILED, PASSED, PASSED]),
            ("a positive result", operated(result=1), [FAILED, PASSED, PASSED]),
            ("the check fails", dataclasses.replace(GOOD, checked=Checked(-1, 3)), [PASSED, FAILED, PASSED]),
            ("an old value", dataclasses.replace(GOOD, checked=Checked(0, 2)), [PASSED, FAILED, PASSED]),
            ("another state", dataclasses.replace(GOOD, retried=Retried(0, 6)), [PASSED, FAILED, PASSED]),
            ("an error again", dataclasses.replace(GOOD, retried=Retried(-1, 7)), [PASSED, FAILED, PASSED]),
            ("just in time", operated(longer=LONGER_MS), [PASSED, PASSED, PASSED]),
            ("too late", operated(longer=LONGER_MS + 1), [PASSED, PASSED, FAILED]),
        ):
            with self.subTest(name):
                self.assertEqual(verdicts(run), expected)

    def test_the_state_counts_only_when_the_operation_restores_it(self) -> None:
        reading = dataclasses.replace(SCENARIO, restores_state=False)
        self.assertEqual(verdicts(dataclasses.replace(GOOD, retried=None), scenario=reading), [PASSED, PASSED, PASSED])

    def test_a_run_that_ended_early_is_judged_by_what_was_over(self) -> None:
        for name, run, outcome, expected in (
            ("killed in the operation", Run(), Outcome.KILLED, [FAILED, FAILED, FAILED]),
            ("crashed in the operation", Run(), Outcome.CRASHED, [FAILED, FAILED, NOT_JUDGED]),
            ("killed in the check", Run(operated=GOOD.operated), Outcome.KILLED, [PASSED, FAILED, FAILED]),
            ("crashed in the check", Run(operated=GOOD.operated), Outcome.CRASHED, [PASSED, FAILED, PASSED]),
        ):
            with self.subTest(name):
                self.assertEqual(verdicts(run, outcome), expected)

    def test_a_transfer_that_never_came_is_not_judged(self) -> None:
        self.assertEqual(verdicts(GOOD, Outcome.NOT_FAILED), [])


if __name__ == "__main__":
    unittest.main()
