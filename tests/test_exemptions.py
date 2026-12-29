"""Tests the list of exemptions with files and records made by hand, without Zephyr."""

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from driver_fault_sweep.exemptions import Exemption, ExemptionError, check, exempt, load
from driver_fault_sweep.judgement import Item, Judged, Judgement, Verdict, failed, passed
from driver_fault_sweep.program import Listing, Run, Scenario, Transfer
from driver_fault_sweep.report import EXIT_FAILED, EXIT_PASSED, Report, as_json, exit_code, table
from driver_fault_sweep.sweep import Outcome, Pair, Result, Status

TRANSFERS = (Transfer(1, 0x48, "write", 1, 1, 0), Transfer(2, 0x48, "read", 0, 2, 0))
LISTING = Listing("1.2.3", "a board", tuple(Scenario(name, "a device", 2, False, 3) for name in ("one", "two")))
SWEPT = Result("one", Status.SWEPT, Run(transfers=TRANSFERS))
ENTRY = {
    "scenario": "one",
    "number": 2,
    "transfer": "0x48 read 2 bytes, first byte 0x00",
    "item": "error_return",
    "reason": "It reads again",
}
EXEMPTION = Exemption("one", 2, "0x48 read 2 bytes, first byte 0x00", Item.ERROR_RETURN, "It reads again")
FILE = Path("a list")


def judged(number: int = 2, **others: Judgement) -> Judged:
    """A pair that hid its error, and passed the rest if nothing else is said."""
    judgements = {Item.ERROR_RETURN: failed("no error"), Item.RECOVERY: passed(""), Item.TIME: passed("")}
    judgements.update({Item[name.upper()]: judgement for name, judgement in others.items()})
    return Judged(Pair("one", number, Outcome.FINISHED, Run(transfers=TRANSFERS)), judgements)


def report(*pairs: Judged) -> Report:
    return Report(LISTING, (), (SWEPT,), exempt((EXEMPTION,), pairs), (EXEMPTION,))


class Load(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "exemptions.json"

    def problem(self, content: Any) -> str:
        self.file.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
        with self.assertRaises(ExemptionError) as caught:
            load(self.file)
        return str(caught.exception)

    def test_a_right_list(self) -> None:
        for entries, expected in (([ENTRY], (EXEMPTION,)), ([], ())):
            self.file.write_text(json.dumps({"exemptions": entries}), encoding="utf-8")
            self.assertEqual(load(self.file), expected)

    # Covers: F03-10
    def test_without_a_reason_it_names_the_exemption(self) -> None:
        for reason in ("", " \n"):
            text = self.problem({"exemptions": [ENTRY, {**ENTRY, "number": 1, "reason": reason}]})
            self.assertIn("Exemption 2 (scenario one, number 1, item error_return) has no reason", text)
            self.assertNotIn("Exemption 1", text)

    # Covers: F03-10
    def test_all_problems_are_there_at_one_time(self) -> None:
        text = self.problem({"exemptions": [{**ENTRY, "reason": ""}, {**ENTRY, "item": "speed"}]})
        self.assertEqual(len(text.splitlines()), 2)
        self.assertIn("has the item speed, which is none of error_return, recovery, time", text)

    def test_what_is_no_list_of_exemptions(self) -> None:
        without_reason = {name: value for name, value in ENTRY.items() if name != "reason"}
        for name, content, expected in (
            ("no JSON", "{", "is not JSON"),
            ("a list alone", [ENTRY], "needs one list with the name exemptions"),
            ("another name", {"exemption": []}, "needs one list with the name exemptions"),
            ("one name too many", {"exemptions": [], "more": 1}, "needs one list with the name exemptions"),
            ("a text as an entry", {"exemptions": ["one"]}, "Exemption 1 needs the fields"),
            ("a field that is missing", {"exemptions": [without_reason]}, "needs the fields"),
            ("a field that nobody knows", {"exemptions": [{**ENTRY, "until": "2030"}]}, "needs the fields"),
            ("a number as text", {"exemptions": [{**ENTRY, "number": "2"}]}, "wrong type in number"),
            ("true as a number", {"exemptions": [{**ENTRY, "number": True}]}, "wrong type in number"),
            ("twice the same", {"exemptions": [ENTRY, ENTRY]}, "one, k=2, error return is there more than once"),
        ):
            with self.subTest(name):
                self.assertIn(expected, self.problem(content))


class Check(unittest.TestCase):
    # Covers: F03-11
    def test_what_does_not_fit_is_named(self) -> None:
        for name, exemption, expected in (
            ("scenario", Exemption("three", 2, "", Item.TIME, "why"), "three, k=2, time does not fit"),
            ("number", Exemption("one", 3, "", Item.TIME, "why"), "there is no such transfer, only 2 in all"),
            (
                "transfer",
                Exemption("one", 1, EXEMPTION.transfer, Item.TIME, "why"),
                "the transfer is 0x48 write 1 byte",
            ),
        ):
            with self.subTest(name), self.assertRaises(ExemptionError) as caught:
                check(FILE, (EXEMPTION, exemption), LISTING, (SWEPT,))
            self.assertIn(expected, str(caught.exception))
            self.assertEqual(len(str(caught.exception).splitlines()), 1)

    def test_only_what_was_tried_is_compared(self) -> None:
        other = Exemption("two", 9, "not the transfer", Item.TIME, "why")
        not_ready = Result("two", Status.NOT_READY, Run(), reason="not right")
        for results in ((SWEPT,), (SWEPT, not_ready)):
            check(FILE, (EXEMPTION, other), LISTING, results)

    def test_a_scenario_without_transfers(self) -> None:
        with self.assertRaises(ExemptionError):
            check(FILE, (EXEMPTION,), LISTING, (Result("one", Status.NOTHING_TO_FAIL, Run()),))


class Exempt(unittest.TestCase):
    # Covers: F03-9
    def test_only_the_listed_failure_does_not_count(self) -> None:
        for name, pair, expected in (
            ("only what is listed", judged(), EXIT_PASSED),
            ("the recovery failed too", judged(recovery=failed("old value")), EXIT_FAILED),
            ("the time failed too", judged(time=failed("too long")), EXIT_FAILED),
            ("the time is not known", judged(time=Judgement(Verdict.NOT_JUDGED, "")), EXIT_FAILED),
            ("the same item of another transfer", judged(number=1), EXIT_FAILED),
        ):
            with self.subTest(name):
                self.assertEqual(exit_code(report(pair)), expected)

    # Covers: F03-12
    def test_the_table_counts_the_exemptions_and_has_the_reasons(self) -> None:
        reason = "one, k=2, error return: It reads again"
        self.assertEqual(table(report(judged())).splitlines()[-2:], ["Exemptions used: 1", reason])
        not_used = report(judged(error_return=passed("")))
        self.assertEqual(table(not_used).splitlines()[-2:], ["Exemptions not used: 1", reason])
        self.assertNotIn("Exemptions", table(report(judged(number=1))))

    # Covers: F03-12
    def test_the_file_has_the_exemptions_too(self) -> None:
        for pair, used in ((judged(), True), (judged(error_return=passed("")), False)):
            self.assertEqual(as_json(report(pair))["exemptions"], [{**ENTRY, "used": used}])


if __name__ == "__main__":
    unittest.main()
