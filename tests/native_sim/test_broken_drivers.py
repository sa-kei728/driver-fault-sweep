"""Tests the judgement with the unmodified drivers, and with the one of the P3T1755 broken on purpose.

These tests build programs for native_sim, so they need Ubuntu and Zephyr:
  python3 scripts/zephyr.py tool-tests
"""

from __future__ import annotations

import errno
import functools
import time
import unittest
from pathlib import Path

from programs import PATCHES, UNMODIFIED, operated, program

from driver_fault_sweep.judgement import Item, Judged, Judgement, Verdict, judge, judge_values
from driver_fault_sweep.normal import try_values
from driver_fault_sweep.program import TIME_LIMIT, listing
from driver_fault_sweep.sweep import sweep

Name = tuple[str, int]
# The items that a driver of the P3T1755 is broken for.
ALL = {Item.ERROR_RETURN, Item.RECOVERY, Item.TIME}
# The unmodified driver of the SB-TSI leaves a mixture of two values when the read of the fraction fails.
MIXTURE: Name = ("SC-8", 2)
# The pairs in which the read of the temperature fails, and the one in which a one-shot reading cannot start.
READS: tuple[Name, ...] = (("SC-1", 1), ("SC-2", 2))
START: Name = ("SC-2", 1)
# The pairs in which the resume fails: the read of the configuration, and its write.
RESUMES: tuple[Name, ...] = (("SC-4", 1), ("SC-4", 2))
# The normal check of the P3T1755, and its values below 0 in millionths.
NORMAL = "NC-1"
BELOW_ZERO = {-128_000_000, -10_500_000}


@functools.cache
def judged(broken_driver: str = UNMODIFIED) -> dict[Name, Judged]:
    known = listing(program(broken_driver)).scenarios
    pairs = judge(known, sweep(program(broken_driver), known))
    return {(judged.pair.scenario, judged.pair.number): judged for judged in pairs}


def failures(broken_driver: str = UNMODIFIED) -> dict[Name, set[Item]]:
    """The items that failed, without the pairs that passed, and without the driver of the SB-TSI: it is never broken."""
    found = {
        name: {item for item, judgement in pair.judgements.items() if judgement.verdict is Verdict.FAILED}
        for name, pair in judged(broken_driver).items()
        if name[0] != MIXTURE[0]
    }
    return {name: items for name, items in found.items() if items}


def reason(broken_driver: str, name: Name, item: Item) -> str:
    return judged(broken_driver)[name].judgements[item].reason


@functools.cache
def values(broken_driver: str = UNMODIFIED) -> dict[tuple[str, int], Judgement | None]:
    """The judgement of each value of each normal check."""
    checks = listing(program(broken_driver)).normal_checks
    pairs = judge_values(checks, try_values(program(broken_driver), checks))
    return {(value.pair.check, value.pair.value_micro): value.judgement for value in pairs}


def value_failures(broken_driver: str) -> dict[tuple[str, int], str]:
    """The reasons of the values that failed."""
    return {
        name: judgement.reason
        for name, judgement in values(broken_driver).items()
        if judgement and judgement.verdict is Verdict.FAILED
    }


def running(program: Path) -> list[str]:
    """The processes of the program. One may end while this looks at it."""
    found = []
    for process in Path("/proc").glob("[0-9]*"):
        try:
            if (process / "exe").resolve() == program.resolve():
                found.append(process.name)
        except OSError:
            continue
    return found


class UnmodifiedDriver(unittest.TestCase):
    # Covers: F03-15, F07-2
    def test_passes_everything_except_one_problem_of_the_sb_tsi(self) -> None:
        self.assertEqual(len(judged()), 12)
        for name, pair in judged().items():
            with self.subTest(pair=name):
                expected = dict.fromkeys(Item, Verdict.PASSED)
                if name == MIXTURE:
                    expected[Item.REMAINING_VALUE] = Verdict.FAILED
                self.assertEqual({item: found.verdict for item, found in pair.judgements.items()}, expected)

    # Covers: F03-15
    def test_a_mixture_of_two_values_fails_the_remaining_value(self) -> None:
        self.assertIn(
            "left the value 30.75, neither 20.75 from before nor 30.25",
            reason(UNMODIFIED, MIXTURE, Item.REMAINING_VALUE),
        )

    # Covers: F03-16
    def test_an_old_value_passes_the_remaining_value(self) -> None:
        self.assertIn("left the value 20", reason(UNMODIFIED, ("SC-5", 1), Item.REMAINING_VALUE))

    def test_reads_each_value_without_a_fault(self) -> None:
        self.assertEqual(len(values()), 13)
        for name, judgement in values().items():
            with self.subTest(value=name):
                self.assertIs(judgement and judgement.verdict, Verdict.PASSED)

    # Covers: F07-3
    def test_returns_the_same_as_in_the_handwritten_tests(self) -> None:
        for name in (("SC-1", 1), ("SC-2", 1), ("SC-4", 1), ("SC-4", 2)):
            with self.subTest(pair=name):
                self.assertEqual(operated(judged()[name].pair.run).result, -errno.EIO)


class BrokenDriver(unittest.TestCase):
    # Covers: F03-1
    def test_that_ignores_an_error_fails_the_error_return(self) -> None:
        # It also makes a value of the 0 that it never received.
        found = {Item.ERROR_RETURN, Item.REMAINING_VALUE}
        self.assertEqual(failures("ignores_read_error"), dict.fromkeys(READS, found))
        self.assertIn("left the value 0, neither 20", reason("ignores_read_error", READS[0], Item.REMAINING_VALUE))

    # Covers: F03-2
    def test_that_returns_errors_from_then_on_fails_the_recovery(self) -> None:
        self.assertEqual(failures("stays_broken"), {name: {Item.RECOVERY} for name in READS})
        self.assertIn("returned -5", reason("stays_broken", READS[0], Item.RECOVERY))

    # Covers: F03-3
    def test_that_gives_its_old_value_fails_the_recovery(self) -> None:
        self.assertEqual(failures("keeps_old_value"), {name: {Item.RECOVERY} for name in READS})
        self.assertIn("gave 20000000, not 40000000", reason("keeps_old_value", READS[0], Item.RECOVERY))

    # Covers: F03-4
    def test_that_loses_the_configuration_fails_the_recovery(self) -> None:
        self.assertEqual(failures("ignores_resume_error"), {RESUMES[1]: {Item.ERROR_RETURN, Item.RECOVERY}})
        self.assertIn("left the state 0, not 1", reason("ignores_resume_error", RESUMES[1], Item.RECOVERY))

    # Covers: F03-14
    def test_that_returns_an_error_from_a_second_resume_fails_the_recovery(self) -> None:
        self.assertEqual(failures("keeps_resume_error"), {name: {Item.RECOVERY} for name in RESUMES})
        for name in RESUMES:
            with self.subTest(pair=name):
                self.assertIn("done again, returned -5", reason("keeps_resume_error", name, Item.RECOVERY))

    # Covers: F03-5
    def test_that_waits_fails_the_time(self) -> None:
        # Not in the measured time.
        program("waits")
        started = time.monotonic()
        found = failures("waits")
        self.assertLess(time.monotonic() - started, TIME_LIMIT)
        self.assertEqual(found, {name: {Item.TIME} for name in READS})

    # Covers: F03-6
    def test_that_never_comes_back_fails_the_time_and_leaves_no_process(self) -> None:
        self.assertEqual(failures("stops"), {START: ALL})
        self.assertIn("killed after 5 seconds", reason("stops", START, Item.TIME))
        self.assertEqual(running(program("stops")), [])

    # Covers: F03-7
    def test_that_crashes_fails_with_the_way_it_ended(self) -> None:
        for broken_driver, how in (("crashes", "ended with SIGSEGV"), ("panics", "ended with the exit code 1")):
            with self.subTest(broken_driver=broken_driver):
                self.assertEqual(failures(broken_driver), {START: {Item.ERROR_RETURN, Item.RECOVERY}})
                for item in ALL:
                    self.assertIn(how, reason(broken_driver, START, item))

    # Covers: F03-8
    def test_that_returns_no_error_is_told_apart_by_its_value(self) -> None:
        self.assertEqual(failures("retries"), {name: {Item.ERROR_RETURN} for name in READS})
        for name in READS:
            with self.subTest(pair=name):
                self.assertIs(judged("retries")[name].value_is_right, True)
                self.assertIs(judged("ignores_read_error")[name].value_is_right, False)
                self.assertIsNone(judged()[name].value_is_right)

    # Covers: F03-21
    def test_that_returns_an_error_without_a_fault_fails_the_normal_check(self) -> None:
        found = value_failures("refuses_negative")
        self.assertEqual(set(found), {(NORMAL, value) for value in BELOW_ZERO})
        for reason in found.values():
            self.assertIn("returned -5", reason)
        self.assertEqual(failures("refuses_negative"), {})

    # Covers: F03-22
    def test_that_gives_another_value_without_a_fault_fails_the_normal_check(self) -> None:
        found = value_failures("drops_sign")
        self.assertEqual(set(found), {(NORMAL, value) for value in BELOW_ZERO})
        self.assertIn("gave 10.5, not -10.5", found[NORMAL, -10_500_000])
        self.assertEqual(failures("drops_sign"), {})

    # Covers: F07-1
    def test_there_is_one_for_each_item_alone(self) -> None:
        names = [patch.stem for patch in PATCHES.glob("*.patch")]
        alone = {frozenset(items) for name in names for items in failures(name).values() if len(items) == 1}
        self.assertEqual(alone, {frozenset({item}) for item in ALL})


if __name__ == "__main__":
    unittest.main()
