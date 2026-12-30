"""Tests the judgement with the unmodified drivers, with drivers broken on purpose, and with corrected ones.

These tests build programs for native_sim, so they need Ubuntu and Zephyr:
  python3 scripts/zephyr.py tool-tests
"""

from __future__ import annotations

import errno
import functools
import time
import unittest
from pathlib import Path

from programs import CORRECTIONS, PATCHES, UNMODIFIED, UNMODIFIED_PATTERN, corrected, operated, program

from driver_fault_sweep.judgement import Item, Judged, Judgement, Verdict, judge, judge_values
from driver_fault_sweep.normal import try_values
from driver_fault_sweep.program import FILLS, TIME_LIMIT, listing
from driver_fault_sweep.sweep import sweep

Name = tuple[str, int]
# The items that a driver of the P3T1755 is broken for.
ALL = {Item.ERROR_RETURN, Item.RECOVERY, Item.TIME}
# The unmodified driver of the SB-TSI leaves a mixture of two values when the read of the fraction fails.
MIXTURE: Name = ("SC-8", 2)
# The one of the MCP7940N writes a byte that it never read. Which of the two shows depends on the build.
SET_BIT: Name = ("SC-9", 1)
KEEP_BIT: Name = ("SC-10", 1)
GARBAGE = {Item.ERROR_RETURN, Item.RECOVERY, Item.REMAINING_VALUE}
# The one of the AT24 tries again on purpose, so app/exemptions.json has these.
RETRIED = {name: {Item.ERROR_RETURN} for name in (("SC-13", 1), ("SC-13", 2), ("SC-13", 3), ("SC-14", 1))}
KNOWN: dict[str, dict[Name, set[Item]]] = {
    UNMODIFIED: {MIXTURE: {Item.REMAINING_VALUE}, KEEP_BIT: GARBAGE, **RETRIED},
    UNMODIFIED_PATTERN: {MIXTURE: {Item.REMAINING_VALUE}, SET_BIT: GARBAGE, **RETRIED},
}
# The scenarios of the drivers that tests/native_sim/corrected_drivers/ corrects, and how many pairs they have.
CORRECTED = {"sb_tsi": ({"SC-8"}, 2), "mcp7940n": ({"SC-9", "SC-10", "SC-11", "SC-12"}, 12)}
# The pairs in which the read of the temperature fails, and the one in which a one-shot reading cannot start.
READS: tuple[Name, ...] = (("SC-1", 1), ("SC-2", 2))
START: Name = ("SC-2", 1)
# The pairs in which the resume fails: the read of the configuration, and its write.
RESUMES: tuple[Name, ...] = (("SC-4", 1), ("SC-4", 2))
# The pairs in which the write of one of 4 bytes fails.
WRITES: tuple[Name, ...] = (("SC-11", 1), ("SC-11", 2), ("SC-11", 3), ("SC-11", 4))
# The values of the normal checks of the P3T1755 below 0, and the pairs with the last byte of the memory.
BELOW_ZERO = {(check, value) for check in ("NC-1", "NC-6") for value in ("value -128", "value -10.5")}
LAST_BYTE = {("NC-4", "1 byte at the offset 63"), ("NC-4", "64 bytes at the offset 0")}
# All values of the measurement on request, which the P3T1755 needs 12 ms for.
ON_REQUEST = {("NC-6", f"value {value}") for value in ("-128", "-10.5", "0", "25.5", "127.9375")}


@functools.cache
def judged(broken_driver: str = UNMODIFIED) -> dict[Name, Judged]:
    known = listing(program(broken_driver)).scenarios
    pairs = judge(known, sweep(program(broken_driver), known))
    return {(judged.pair.scenario, judged.pair.number): judged for judged in pairs}


def failures(broken_driver: str) -> dict[Name, set[Item]]:
    """The items that failed, without the pairs that passed, and without those that fail in the unmodified drivers."""
    found = {
        name: {item for item, judgement in pair.judgements.items() if judgement.verdict is Verdict.FAILED}
        for name, pair in judged(broken_driver).items()
        if name not in KNOWN[UNMODIFIED]
    }
    return {name: items for name, items in found.items() if items}


def reason(broken_driver: str, name: Name, item: Item) -> str:
    return judged(broken_driver)[name].judgements[item].reason


@functools.cache
def values(broken_driver: str) -> dict[tuple[str, str], Judgement | None]:
    """The judgement of each value of each normal check."""
    checks = listing(program(broken_driver)).normal_checks
    pairs = judge_values(checks, try_values(program(broken_driver), checks))
    return {(value.pair.check, value.pair.tried()): value.judgement for value in pairs}


def value_failures(broken_driver: str) -> dict[tuple[str, str], str]:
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
    # Covers: F02-9, F03-15, F07-2
    def test_passes_everything_except_the_known_problems_and_the_retries(self) -> None:
        for build, known in KNOWN.items():
            self.assertEqual(len(judged(build)), 28)
            for name, pair in judged(build).items():
                with self.subTest(build=build, pair=name):
                    expected = {
                        item: Verdict.FAILED if item in known.get(name, set()) else Verdict.PASSED for item in Item
                    }
                    self.assertEqual({item: found.verdict for item, found in pair.judgements.items()}, expected)

    # Covers: F03-17
    def test_a_register_with_a_byte_that_was_never_read_fails_the_remaining_value(self) -> None:
        for build, name, left in (
            (UNMODIFIED_PATTERN, SET_BIT, "0xee at the address 0x03, neither 0x1b from before nor 0x0b"),
            (UNMODIFIED, KEEP_BIT, "0x08 at the address 0x03, neither 0x03 from before nor 0x0b"),
        ):
            with self.subTest(pair=name):
                self.assertIn(left, reason(build, name, Item.REMAINING_VALUE))

    # Covers: F03-18
    def test_new_bytes_next_to_old_ones_pass_the_remaining_value(self) -> None:
        pair = judged()["SC-11", 3]
        baseline = judged()["SC-11", 4]
        self.assertIs(pair.judgements[Item.REMAINING_VALUE].verdict, Verdict.PASSED)
        # One byte less than when only the last write fails.
        self.assertNotEqual(operated(pair.pair.run).after.state, operated(baseline.pair.run).after.state)

    # Covers: F03-15
    def test_a_mixture_of_two_values_fails_the_remaining_value(self) -> None:
        self.assertIn(
            "left the value 30.75, neither 20.75 from before nor 30.25",
            reason(UNMODIFIED, MIXTURE, Item.REMAINING_VALUE),
        )

    # Covers: F03-16
    def test_an_old_value_passes_the_remaining_value(self) -> None:
        self.assertIn("left the value 20", reason(UNMODIFIED, ("SC-5", 1), Item.REMAINING_VALUE))

    # Covers: F02-10, F03-25, F03-26
    def test_reads_each_value_without_a_fault(self) -> None:
        for build in KNOWN:
            self.assertEqual(len(values(build)), 26)
            for name, judgement in values(build).items():
                with self.subTest(build=build, value=name):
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
        self.assertIn(
            "left 0x00 at the address 0x01, not 0x01", reason("ignores_resume_error", RESUMES[1], Item.RECOVERY)
        )

    # Covers: F03-14
    def test_that_returns_an_error_from_a_second_resume_fails_the_recovery(self) -> None:
        self.assertEqual(failures("keeps_resume_error"), {name: {Item.RECOVERY} for name in RESUMES})
        for name in RESUMES:
            with self.subTest(pair=name):
                self.assertIn("done again, returned -5", reason("keeps_resume_error", name, Item.RECOVERY))

    # Covers: F03-19
    def test_that_writes_nothing_after_a_failure_fails_the_recovery(self) -> None:
        self.assertEqual(failures("stops_writing"), {name: {Item.RECOVERY} for name in WRITES})
        self.assertIn("The check after the operation gave the bytes", reason("stops_writing", WRITES[0], Item.RECOVERY))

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
        self.assertEqual(set(found), BELOW_ZERO)
        for reason in found.values():
            self.assertIn("returned -5", reason)
        self.assertEqual(failures("refuses_negative"), {})

    # Covers: F03-22
    def test_that_gives_another_value_without_a_fault_fails_the_normal_check(self) -> None:
        found = value_failures("drops_sign")
        self.assertEqual(set(found), BELOW_ZERO)
        self.assertIn("gave 10.5, not -10.5", found["NC-1", "value -10.5"])
        self.assertEqual(failures("drops_sign"), {})

    # Covers: F03-24
    def test_that_skips_the_last_byte_fails_the_normal_checks_with_that_byte(self) -> None:
        self.assertEqual(set(value_failures("skips_last_byte")), LAST_BYTE)
        self.assertEqual(failures("skips_last_byte"), {})

    # Covers: F03-27, F07-5
    def test_that_waits_too_short_fails_the_normal_check_with_every_value(self) -> None:
        for broken_driver in ("no_wait", "wait_5ms", "wait_8ms"):
            with self.subTest(broken_driver):
                self.assertEqual(set(value_failures(broken_driver)), ON_REQUEST)
                self.assertEqual(failures(broken_driver), {})

    # Covers: F04-11
    def test_that_waits_too_short_fails_with_the_time_that_it_waited(self) -> None:
        for broken_driver, waited in (("no_wait", "0"), ("wait_5ms", "5.1"), ("wait_8ms", "8.1")):
            with self.subTest(broken_driver):
                self.assertIn(
                    "gave 40, the value from before, not 25.5. It read the value "
                    f"{waited} ms after the start of the conversion, which needs 12 ms",
                    value_failures(broken_driver)["NC-6", "value 25.5"],
                )

    # Covers: F04-12
    def test_that_starts_no_conversion_fails_with_that(self) -> None:
        found = value_failures("no_start")
        self.assertEqual(set(found), ON_REQUEST)
        for name, why in found.items():
            with self.subTest(value=name):
                self.assertIn("No conversion had started when it read the value", why)

    # Covers: F07-6
    def test_that_waits_too_short_only_after_a_failure_fails_only_the_recovery(self) -> None:
        self.assertEqual(failures("no_wait_after_error"), {("SC-2", 2): {Item.RECOVERY}})
        self.assertEqual(value_failures("no_wait_after_error"), {})

    # Covers: F07-1
    def test_there_is_one_for_each_item_alone(self) -> None:
        names = [patch.stem for patch in PATCHES.glob("*.patch")]
        alone = {frozenset(items) for name in names for items in failures(name).values() if len(items) == 1}
        self.assertEqual(alone, {frozenset({item}) for item in ALL})


class CorrectedDriver(unittest.TestCase):
    # Covers: F07-4
    def test_passes_every_pair_of_its_device(self) -> None:
        self.assertEqual({patch.stem for patch in CORRECTIONS.glob("*.patch")}, set(CORRECTED))
        for patch in CORRECTIONS.glob("*.patch"):
            scenarios, count = CORRECTED[patch.stem]
            for fill in FILLS:
                build = corrected(patch, fill)
                pairs = {name: pair for name, pair in judged(build).items() if name[0] in scenarios}
                self.assertEqual(len(pairs), count)
                for name, pair in pairs.items():
                    with self.subTest(build=build, pair=name):
                        found = {item: judgement.verdict for item, judgement in pair.judgements.items()}
                        self.assertEqual(found, dict.fromkeys(Item, Verdict.PASSED))
                self.assertEqual(value_failures(build), {})


if __name__ == "__main__":
    unittest.main()
