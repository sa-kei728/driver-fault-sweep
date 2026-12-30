"""Tests the sweep over all transfers with the unmodified drivers, and with the one of the P3T1755 broken.

These tests build programs for native_sim, so they need Ubuntu and Zephyr:
  python3 scripts/zephyr.py tool-tests
"""

import dataclasses
import errno
import unittest

from programs import program

from driver_fault_sweep.program import listing
from driver_fault_sweep.sweep import Outcome, Pair, Result, Status, sweep, try_pair


def pairs(results: tuple[Result, ...]) -> list[Pair]:
    return [pair for result in results for pair in result.pairs]


class Sweep(unittest.TestCase):
    results: tuple[Result, ...]

    @classmethod
    def setUpClass(cls) -> None:
        cls.results = sweep(program(), listing(program()).scenarios)

    # Covers: F02-1, F02-8
    def test_each_transfer_of_each_scenario_fails_once(self) -> None:
        tried = [(pair.scenario, pair.number, pair.outcome) for pair in pairs(self.results)]
        expected = [("SC-1", 1), ("SC-2", 1), ("SC-2", 2), ("SC-4", 1), ("SC-4", 2)]
        expected += [("SC-5", 1), ("SC-6", 1), ("SC-6", 2), ("SC-7", 1), ("SC-7", 2), ("SC-8", 1), ("SC-8", 2)]
        expected += [("SC-9", 1), ("SC-9", 2), ("SC-10", 1), ("SC-10", 2)]
        expected += [(name, number) for name in ("SC-11", "SC-12") for number in (1, 2, 3, 4)]
        expected += [("SC-13", 1), ("SC-13", 2), ("SC-13", 3), ("SC-14", 1)]
        self.assertEqual(tried, [(*pair, Outcome.FINISHED) for pair in expected])
        for pair in pairs(self.results):
            failed = [transfer.number for transfer in pair.run.transfers if transfer.result == -errno.EIO]
            self.assertEqual(failed, [pair.number])

    # Covers: F02-2
    def test_a_scenario_without_transfers_counts_no_pair(self) -> None:
        statuses = {result.scenario: result.status for result in self.results}
        swept = {f"SC-{number}": Status.SWEPT for number in range(1, 15)}
        self.assertEqual(statuses, {**swept, "SC-3": Status.NOTHING_TO_FAIL})
        self.assertEqual(len(pairs(self.results)), 28)

    # Covers: F02-3
    def test_the_order_of_the_pairs_changes_nothing(self) -> None:
        forwards = pairs(self.results)
        backwards = [try_pair(program(), pair.scenario, pair.number) for pair in reversed(forwards)]
        self.assertEqual(backwards[::-1], forwards)

    # Covers: F02-4
    def test_a_driver_that_stops_or_crashes_hides_no_other_pair(self) -> None:
        for broken_driver, outcome, reason in (
            ("stops", Outcome.KILLED, "The program was killed after 5 seconds"),
            ("crashes", Outcome.CRASHED, "The program ended with SIGSEGV"),
        ):
            with self.subTest(broken_driver=broken_driver):
                broken = program(broken_driver)
                results = pairs(sweep(broken, listing(broken).scenarios))
                hit = [pair for pair in results if pair.outcome is not Outcome.FINISHED]
                self.assertEqual([(pair.scenario, pair.number, pair.outcome) for pair in hit], [("SC-2", 1, outcome)])
                self.assertIn(reason, hit[0].reason)
                # The failed transfer is in the record, although the program did not end by itself.
                self.assertEqual([transfer.result for transfer in hit[0].run.transfers], [-errno.EIO])
                others = [pair for pair in pairs(self.results) if (pair.scenario, pair.number) != ("SC-2", 1)]
                self.assertEqual([pair for pair in results if pair.outcome is Outcome.FINISHED], others)

    # Covers: F02-5
    def test_a_scenario_that_is_wrong_without_a_fault_is_not_swept(self) -> None:
        wrong = [
            dataclasses.replace(scenario, expected_micro=31_000_000) if scenario.name == "SC-2" else scenario
            for scenario in listing(program()).scenarios
        ]
        results = {result.scenario: result for result in sweep(program(), wrong)}
        self.assertEqual((results["SC-2"].status, results["SC-2"].pairs), (Status.NOT_READY, ()))
        self.assertIn("gave 30000000, not 31000000", results["SC-2"].reason)
        others = {result.scenario: result for result in self.results if result.scenario != "SC-2"}
        self.assertEqual({name: result for name, result in results.items() if name != "SC-2"}, others)

    # Covers: F02-6
    def test_a_transfer_that_never_comes_is_no_result_of_the_driver(self) -> None:
        for result in self.results:
            assert result.baseline is not None
            beyond = len(result.baseline.transfers) + 1
            with self.subTest(scenario=result.scenario):
                pair = try_pair(program(), result.scenario, beyond)
                self.assertEqual(pair.outcome, Outcome.NOT_FAILED)
                self.assertIn(f"before transfer {beyond}", pair.reason)

    # Covers: F02-7
    def test_three_sweeps_give_the_same(self) -> None:
        for _ in range(2):
            self.assertEqual(sweep(program(), listing(program()).scenarios), self.results)


if __name__ == "__main__":
    unittest.main()
