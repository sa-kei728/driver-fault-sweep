"""Tests the injection of faults with the unmodified driver of the P3T1755.

These tests build a program for native_sim, so they need Ubuntu and Zephyr:
  python3 scripts/zephyr.py tool-tests
"""

import dataclasses
import errno
import os
import subprocess
import unittest
from pathlib import Path

from programs import operated, program

from driver_fault_sweep.program import ProgramError, Transfer, run, run_value

ONESHOT = 0x49
CONFIGURATION = 0x01
TEMPERATURE = 0x00


class FaultInjection(unittest.TestCase):
    program: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls.program = program()

    # Covers: F01-1
    def test_only_the_chosen_transfer_fails(self) -> None:
        done = run(self.program, "SC-2", fail=2)
        self.assertEqual([transfer.result for transfer in done.transfers], [0, -errno.EIO])
        self.assertEqual(operated(done).result, -errno.EIO)

        done = run(self.program, "SC-2", fail=1)
        self.assertEqual([transfer.result for transfer in done.transfers], [-errno.EIO])

    # Covers: F01-2
    def test_without_a_fault_the_driver_sees_what_the_emulator_returns(self) -> None:
        recorded = run(self.program, "SC-2")
        detached = run(self.program, "SC-2", detached=True)
        self.assertEqual(dataclasses.replace(recorded, transfers=()), detached)
        self.assertEqual((operated(detached).result, operated(detached).after.value_micro), (0, 30_000_000))
        # Otherwise both runs would be the same, and the comparison would show nothing.
        self.assertEqual((len(recorded.transfers), len(detached.transfers)), (2, 0))

    # Covers: F01-3
    def test_a_failed_transfer_does_not_reach_the_emulator(self) -> None:
        failed = run(self.program, "SC-4", fail=2)
        self.assertEqual([transfer.result for transfer in failed.transfers], [0, -errno.EIO])
        self.assertEqual(operated(failed).after, failed.before)
        # The same write changes the register when it is not failed.
        passed = run(self.program, "SC-4")
        self.assertEqual(operated(passed).result, 0)
        self.assertNotEqual(operated(passed).after, passed.before)

    # Covers: F01-4
    def test_the_source_of_zephyr_stays_unchanged(self) -> None:
        for scenario in ("SC-1", "SC-2", "SC-3", "SC-4", "SC-5", "SC-6", "SC-7"):
            run(self.program, scenario, fail=1)
        status = ["git", "-C", os.environ["ZEPHYR_BASE"], "status", "--porcelain"]
        self.assertEqual(subprocess.run(status, check=True, capture_output=True, text=True).stdout, "")

    # Covers: F01-5
    def test_the_record_says_what_each_transfer_was(self) -> None:
        self.assertEqual(
            run(self.program, "SC-2").transfers,
            (
                Transfer(1, ONESHOT, "write", CONFIGURATION, 1, 0),
                Transfer(2, ONESHOT, "read", TEMPERATURE, 2, 0),
            ),
        )

    def test_a_wrong_use_stops_with_a_message(self) -> None:
        with self.assertRaisesRegex(ProgramError, "ended with 2\nThere is no such scenario"):
            run(self.program, "SC-99")
        with self.assertRaisesRegex(ProgramError, "ended with 2\nTransfers count from 1"):
            run(self.program, "SC-2", fail=0)
        with self.assertRaisesRegex(ProgramError, "ended with 2\nWithout recording, no transfer can fail"):
            run(self.program, "SC-2", fail=1, detached=True)
        with self.assertRaisesRegex(ProgramError, "ended with 2\nThe normal check has no such value"):
            run_value(self.program, "NC-1", 6)


if __name__ == "__main__":
    unittest.main()
