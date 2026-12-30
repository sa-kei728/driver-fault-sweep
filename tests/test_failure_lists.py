"""Tests the exemptions and the known problems with files and records made by hand, without Zephyr."""

import dataclasses
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from driver_fault_sweep.failure_lists import Kind, Listed, ListError, check, exempt, load
from driver_fault_sweep.judgement import Item, Judged, Judgement, Verdict, failed, judge_value, passed
from driver_fault_sweep.normal import ValuePair
from driver_fault_sweep.program import Content, Listing, NormalCheck, Reading, Run, Scenario, Transfer, ValueRun
from driver_fault_sweep.record import as_json
from driver_fault_sweep.report import EXIT_FAILED, EXIT_NOT_TESTED, EXIT_PASSED, Report, exit_code, table
from driver_fault_sweep.sweep import Outcome, Pair, Result, Status
from driver_fault_sweep.trials import Trial

TRANSFERS = (Transfer(1, 0x48, "write", 1, 1, 0), Transfer(2, 0x48, "read", 0, 2, 0))
LISTING = Listing("1.2.3", "a board", "zero", tuple(Scenario(name, "a device", 2, False, 3) for name in ("one", "two")))
SWEPT = Result("one", Status.SWEPT, Run(transfers=TRANSFERS))
ENTRY = {
    "scenario": "one",
    "number": 2,
    "transfer": "0x48 read 2 bytes, first byte 0x00",
    "item": "error_return",
    "reason": "It reads again",
}
EXEMPTION = Listed("one", 2, "0x48 read 2 bytes, first byte 0x00", Item.ERROR_RETURN, "It reads again")
FILE = Path("a list")


def judged(number: int = 2, **others: Judgement) -> Judged:
    """A pair that hid its error, and passed the rest if nothing else is said."""
    judgements = {**dict.fromkeys(Item, passed("")), Item.ERROR_RETURN: failed("no error")}
    judgements.update({Item[name.upper()]: judgement for name, judgement in others.items()})
    return Judged(Pair("one", number, Outcome.FINISHED, Run(transfers=TRANSFERS)), judgements)


def report(*pairs: Judged) -> Report:
    return Report(LISTING, (), (Trial("zero", (SWEPT,), exempt((EXEMPTION,), pairs)),), (EXEMPTION,))


class Load(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "exemptions.json"

    def problem(self, content: Any) -> str:
        self.file.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
        with self.assertRaises(ListError) as caught:
            load(self.file, Kind.EXEMPTIONS)
        return str(caught.exception)

    def test_a_right_list(self) -> None:
        for entries, expected in (([ENTRY], (EXEMPTION,)), ([], ())):
            self.file.write_text(json.dumps({"exemptions": entries}), encoding="utf-8")
            self.assertEqual(load(self.file, Kind.EXEMPTIONS), expected)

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
        self.assertIn("has the item speed, which is none of error_return, recovery, time, remaining_value", text)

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
            ("scenario", Listed("three", 2, "", Item.TIME, "why"), "three, k=2, time does not fit"),
            ("number", Listed("one", 3, "", Item.TIME, "why"), "there is no such transfer, only 2 in all"),
            (
                "transfer",
                Listed("one", 1, EXEMPTION.transfer, Item.TIME, "why"),
                "the transfer is 0x48 write 1 byte",
            ),
        ):
            with self.subTest(name), self.assertRaises(ListError) as caught:
                check(FILE, (EXEMPTION, exemption), LISTING, (SWEPT,))
            self.assertIn(expected, str(caught.exception))
            self.assertEqual(len(str(caught.exception).splitlines()), 1)

    def test_only_what_was_tried_is_compared(self) -> None:
        other = Listed("two", 9, "not the transfer", Item.TIME, "why")
        not_ready = Result("two", Status.NOT_READY, Run(), reason="not right")
        for results in ((SWEPT,), (SWEPT, not_ready)):
            check(FILE, (EXEMPTION, other), LISTING, results)

    def test_a_scenario_without_transfers(self) -> None:
        with self.assertRaises(ListError):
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


class KnownProblems(unittest.TestCase):
    CHECK = NormalCheck("three", "a device", 1, (5_000_000,))

    def report(self, *pairs: Judged, read: int = 5_000_000, known: "tuple[Listed, ...]" = (EXEMPTION,)) -> Report:
        value = ValuePair("three", 1, 5_000_000, Outcome.FINISHED, ValueRun(Content(5_000_000), Reading(0, read)))
        listing = dataclasses.replace(LISTING, normal_checks=(self.CHECK,))
        trial = Trial("zero", (SWEPT,), pairs, (judge_value(self.CHECK, value),))
        return Report(listing, (), (trial,), known=known)

    def test_the_list_has_its_own_name(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "known.json"
            file.write_text(json.dumps({"known_problems": [ENTRY]}), encoding="utf-8")
            self.assertEqual(load(file, Kind.KNOWN_PROBLEMS), (EXEMPTION,))
            with self.assertRaisesRegex(ListError, "one list with the name exemptions"):
                load(file, Kind.EXEMPTIONS)
            file.write_text(json.dumps({"known_problems": [{**ENTRY, "reason": ""}]}), encoding="utf-8")
            with self.assertRaisesRegex(ListError, "Known problem 1 .* has no reason"):
                load(file, Kind.KNOWN_PROBLEMS)

    # Covers: F06-4
    def test_only_a_difference_to_the_list_counts(self) -> None:
        fixed = judged(error_return=passed(""))
        for name, found, expected in (
            ("the same", self.report(judged()), EXIT_PASSED),
            ("no problem and no list", self.report(fixed, known=()), EXIT_PASSED),
            ("not in the list", self.report(judged(), known=()), EXIT_FAILED),
            ("another item failed too", self.report(judged(time=failed("too long"))), EXIT_FAILED),
            ("another transfer failed too", self.report(judged(), judged(number=1)), EXIT_FAILED),
            ("not there any more", self.report(fixed), EXIT_FAILED),
            ("of a pair that was not tried", self.report(judged(number=1, error_return=passed(""))), EXIT_PASSED),
            ("a normal check failed", self.report(judged(), read=6_000_000), EXIT_FAILED),
        ):
            with self.subTest(name):
                self.assertEqual(exit_code(found), expected)

    # Covers: F02-9
    def test_a_problem_of_one_build_is_the_same_problem(self) -> None:
        fixed = judged(error_return=passed(""))
        for name, pairs, expected in (
            ("in both", (judged(), judged()), EXIT_PASSED),
            ("only in the first", (judged(), fixed), EXIT_PASSED),
            ("only in the second", (fixed, judged()), EXIT_PASSED),
            ("in none", (fixed, fixed), EXIT_FAILED),
            ("another one in the second", (judged(), judged(time=failed("too long"))), EXIT_FAILED),
        ):
            trials = tuple(Trial(build, (SWEPT,), (one,)) for build, one in zip(("zero", "pattern"), pairs))
            with self.subTest(name):
                self.assertEqual(exit_code(Report(LISTING, (), trials, known=(EXEMPTION,))), expected)

    def test_what_could_not_be_tested_counts_more_than_the_list(self) -> None:
        not_tested = Judged(Pair("one", 1, Outcome.NOT_FAILED, Run()), {})
        self.assertEqual(exit_code(self.report(judged(), not_tested)), EXIT_NOT_TESTED)

    def test_the_table_and_the_file_have_the_difference(self) -> None:
        reason = "one, k=2, error return: It reads again"
        for name, found, expected in (
            ("the same", self.report(judged()), ["Known problems found: 1", reason]),
            ("gone", self.report(judged(error_return=passed(""))), ["Known problems NOT FOUND: 1", reason]),
            (
                "new",
                self.report(judged(), read=6_000_000, known=()),
                [
                    "NEW problems, not in the list: 2",
                    "one, k=2, error return, in zero: no error",
                    "three, value 5, in zero: Without a fault, the driver gave 6, not 5",
                ],
            ),
        ):
            with self.subTest(name):
                self.assertEqual(table(found).split("\n\n")[-1].splitlines(), expected)
        for pair, there in ((judged(), True), (judged(error_return=passed("")), False)):
            self.assertEqual(as_json(self.report(pair))["known_problems"], [{**ENTRY, "found": there}])
        self.assertIsNone(as_json(report(judged()))["known_problems"])


if __name__ == "__main__":
    unittest.main()
