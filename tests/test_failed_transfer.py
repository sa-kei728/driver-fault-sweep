"""Tests what a pair counts as when its transfer did not fail, with records made by hand, without Zephyr."""

import unittest
from pathlib import Path
from unittest import mock

from driver_fault_sweep import sweep
from driver_fault_sweep.judgement import judge
from driver_fault_sweep.program import Checked, Ending, Listing, Operated, Run, Scenario, Snapshot, Transfer, Unfinished
from driver_fault_sweep.report import EXIT_NOT_TESTED, EXIT_PASSED, Report, exit_code, table
from driver_fault_sweep.sweep import Outcome, Pair, Result, Status, try_pair
from driver_fault_sweep.trials import Trial

SCENARIO = Scenario("one", "a device", 2, False, 3)
LISTING = Listing("1.2.3", "a board", "zero", (SCENARIO,))


def record(*results: int) -> Run:
    """A driver that returned an error, and worked afterwards. That is right only if a transfer failed."""
    transfers = tuple(Transfer(number, 0x48, "read", 0, 2, result) for number, result in enumerate(results, start=1))
    return Run(Snapshot(1), transfers, Operated(-5, 0, Snapshot(2)), None, Checked(0, Snapshot(3)))


def tried(done: Run, number: int) -> Pair:
    with mock.patch.object(sweep, "run", return_value=done):
        return try_pair(Path("a program"), "one", number)


def report(pair: Pair) -> Report:
    baseline = Run(operated=Operated(0, 0, Snapshot(2)), checked=Checked(0, Snapshot(3)))
    results = (Result("one", Status.SWEPT, baseline, (pair,)),)
    return Report(LISTING, (), (Trial("zero", results, judge((SCENARIO,), results)),))


class TryPair(unittest.TestCase):
    # Covers: F02-6
    def test_only_a_transfer_that_failed_says_something_about_the_driver(self) -> None:
        for name, results, outcome, code in (
            ("it failed", (0, -5), Outcome.FINISHED, EXIT_PASSED),
            ("it succeeded", (0, 0), Outcome.NOT_FAILED, EXIT_NOT_TESTED),
            ("another one failed", (-5, 0), Outcome.NOT_FAILED, EXIT_NOT_TESTED),
            ("it failed in another way", (0, -6), Outcome.NOT_FAILED, EXIT_NOT_TESTED),
            ("it never came", (0,), Outcome.NOT_FAILED, EXIT_NOT_TESTED),
        ):
            with self.subTest(name):
                pair = tried(record(*results), 2)
                self.assertIs(pair.outcome, outcome)
                self.assertEqual(exit_code(report(pair)), code)

    def test_the_table_says_what_the_transfer_did(self) -> None:
        shown = table(report(tried(record(0, 0), 2)))
        self.assertRegex(shown, r"one +2 +TEST ERROR .*Transfer 2 had to fail with -5, but its result was 0")

    def test_a_program_that_crashed_needs_the_failure_too(self) -> None:
        for result, outcome in ((-5, Outcome.CRASHED), (0, Outcome.NOT_FAILED)):
            stop = Unfinished(Ending.CRASHED, "It crashed", "its output")
            runs = mock.patch.multiple(
                sweep, run=mock.Mock(side_effect=stop), parse=mock.Mock(return_value=record(result))
            )
            with self.subTest(result), runs:
                pair = try_pair(Path("a program"), "one", 1)
                self.assertIs(pair.outcome, outcome)
                self.assertIn("It crashed", pair.reason)


if __name__ == "__main__":
    unittest.main()
