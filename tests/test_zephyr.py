"""Tests of scripts/zephyr.py: a run that did not test everything must not pass.

Run them from the root of the repository: python3 -m unittest discover -s tests
"""

import sys
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from zephyr import BOARD, TEST_CASES, ZEPHYR_VERSION, judge


def report(statuses: list[str], version: str = ZEPHYR_VERSION, platform: str = BOARD) -> dict[str, Any]:
    cases = [{"identifier": f"case{number}", "status": status} for number, status in enumerate(statuses)]
    return {"environment": {"zephyr_version": version}, "testsuites": [{"platform": platform, "testcases": cases}]}


class Judge(unittest.TestCase):
    def test_all_passed(self) -> None:
        self.assertEqual([], judge(report(["passed"] * TEST_CASES)))

    def test_one_test_is_missing(self) -> None:
        self.assertEqual(["10 tests passed, but it has to be 11"], judge(report(["passed"] * (TEST_CASES - 1))))

    def test_no_suite_at_all(self) -> None:
        nothing = {**report([]), "testsuites": []}
        self.assertEqual(["0 tests passed, but it has to be 11"], judge(nothing))

    def test_filtered_suite_without_cases(self) -> None:
        filtered = {**report([]), "testsuites": [{"platform": BOARD, "status": "filtered"}]}
        self.assertEqual(["0 tests passed, but it has to be 11"], judge(filtered))

    def test_other_results_than_passed(self) -> None:
        for status in ("failed", "blocked", "skipped", "error"):
            with self.subTest(status):
                problems = judge(report(["passed"] * TEST_CASES + [status]))
                self.assertEqual([f"case{TEST_CASES}: {status}"], problems)

    def test_other_version(self) -> None:
        problems = judge(report(["passed"] * TEST_CASES, version="v4.5.0"))
        self.assertEqual([f"Zephyr is v4.5.0, but has to be {ZEPHYR_VERSION}"], problems)

    def test_other_board(self) -> None:
        problems = judge(report(["passed"] * TEST_CASES, platform="native_sim/native"))
        self.assertEqual([f"it ran on native_sim/native, not on {BOARD}"], problems)


if __name__ == "__main__":
    unittest.main()
