"""Tests how a run of one value ends, with output made by hand, without Zephyr."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from driver_fault_sweep.normal import ValuePair, try_values
from driver_fault_sweep.program import Content, Ending, NormalCheck, Reading, Unfinished, ValueRun
from driver_fault_sweep.sweep import Outcome

CHECK = NormalCheck("made up", "no device", 1, (7, 8))
SET = '@ {"event":"value_set","value_micro":7,"before_micro":4,"data":""}\n'
READ = '@ {"event":"value_read","result":0,"value_micro":7,"data":"","conversion":null}\n'


def tried(*runs: str | Unfinished) -> tuple[ValuePair, ...]:
    with patch("driver_fault_sweep.program.launch", side_effect=runs):
        return try_values(Path("no program"), [CHECK])


class TryValues(unittest.TestCase):
    def test_a_value_that_was_not_set_hides_no_other(self) -> None:
        first, second = tried(Unfinished(Ending.CRASHED, "It ended with 1", "refused\n"), SET + READ)
        self.assertEqual((first.outcome, first.run), (Outcome.NOT_SET, ValueRun()))
        self.assertEqual(first.reason, "It ended with 1\nrefused")
        self.assertEqual((second.outcome, second.number, second.value_micro), (Outcome.FINISHED, 2, 8))
        self.assertEqual(second.run, ValueRun(Content(7, "", 4), Reading(0, 7)))

    def test_a_driver_that_does_not_come_back(self) -> None:
        for ending, outcome in ((Ending.KILLED, Outcome.KILLED), (Ending.CRASHED, Outcome.CRASHED)):
            with self.subTest(ending=ending):
                first, _ = tried(Unfinished(ending, "how", SET), SET + READ)
                self.assertEqual((first.outcome, first.run), (outcome, ValueRun(Content(7, "", 4))))


if __name__ == "__main__":
    unittest.main()
