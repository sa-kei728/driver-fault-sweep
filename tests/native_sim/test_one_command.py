"""Tests the one command that builds the program and shows the results, as people and the CI use it."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from driver_fault_sweep.program import FILLS
from driver_fault_sweep.report import EXIT_NOT_TESTED, EXIT_PASSED

ROOT = Path(__file__).resolve().parent.parent.parent
EXEMPTIONS = "app/exemptions.json"
KNOWN_PROBLEMS = "app/known-problems.json"
COMMAND = f"python3 scripts/zephyr.py sweep --exemptions {EXEMPTIONS} --known-problems {KNOWN_PROBLEMS}"
WORKFLOW = ROOT / ".github/workflows/zephyr.yml"
# These tests run on the computer of a developer and in the CI, so both have to come to these judgements.
PASSED = {"error_return": "passed", "recovery": "passed", "time": "passed", "remaining_value": "passed"}
TRANSFERS = {"SC-1": 1, "SC-2": 2, "SC-4": 2, "SC-5": 1, "SC-6": 2, "SC-7": 2, "SC-8": 2}
TRANSFERS.update({"SC-9": 2, "SC-10": 2, "SC-11": 4, "SC-12": 4, "SC-13": 3, "SC-14": 1})
JUDGED = {
    (scenario, number + 1, build): PASSED
    for scenario, count in TRANSFERS.items()
    for number in range(count)
    for build in FILLS
}
MIXTURE = {**PASSED, "remaining_value": "failed"}
GARBAGE = {**dict.fromkeys(PASSED, "failed"), "time": "passed"}
JUDGED.update({("SC-8", 2, "zero"): MIXTURE, ("SC-8", 2, "pattern"): MIXTURE})
RETRIED = {**PASSED, "error_return": "exempt"}
JUDGED.update({name: RETRIED for name in JUDGED if name[0] in ("SC-13", "SC-14")})
JUDGED.update({("SC-9", 1, "pattern"): GARBAGE, ("SC-10", 1, "zero"): GARBAGE})


def sweep(*options: object, **variables: str) -> "subprocess.CompletedProcess[str]":
    """Runs it with the Zephyr of the other tests, in a folder that is not the one of the repository."""
    build = Path(os.environ["DRIVER_FAULT_SWEEP_BUILD"]) / "one-command"
    places = ["--workspace", Path(os.environ["ZEPHYR_BASE"]).parent, "--output", build]
    given = [sys.executable, ROOT / "scripts/zephyr.py", "sweep", *places, *options]
    settings = {**os.environ, **variables}
    folder = tempfile.gettempdir()
    return subprocess.run(list(map(str, given)), cwd=folder, env=settings, check=False, capture_output=True, text=True)


def judged(written: Any) -> dict[tuple[str, int, str], dict[str, str]]:
    return {
        (scenario["name"], pair["number"], build["uninitialized"]): {
            item: found["verdict"] for item, found in build["judgements"].items()
        }
        for scenario in written["scenarios"]
        for pair in scenario["pairs"]
        for build in pair["builds"]
    }


class OneCommand(unittest.TestCase):
    # Covers: F06-1, F06-2, F06-3
    def test_it_builds_and_shows_the_results_without_administrator_rights(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            used, sudo, results = folder / "used", folder / "sudo", folder / "results.json"
            sudo.write_text(f"#!/bin/sh\ntouch '{used}'\nexit 1\n", encoding="utf-8")
            sudo.chmod(0o755)
            done = sweep(
                "--exemptions",
                ROOT / EXEMPTIONS,
                "--known-problems",
                ROOT / KNOWN_PROBLEMS,
                "--json",
                results,
                PATH=f"{folder}{os.pathsep}{os.environ['PATH']}",
            )
            self.assertEqual(done.returncode, EXIT_PASSED, done.stderr)
            self.assertFalse(used.exists())
            self.assertEqual(judged(json.loads(results.read_text(encoding="utf-8"))), JUDGED)
        self.assertRegex(
            done.stdout,
            "^adt7420@4a, at24@50, mcp7940n@6f, p3t1755@48, p3t1755@49, sb-tsi@4c on native_sim/native/64, Zephyr 4.5.1, "
            "uninitialized variables: zero, pattern\n",
        )

    # Covers: F06-2
    def test_the_ci_uses_the_same_command(self) -> None:
        self.assertIn(f"      - run: {COMMAND}\n", WORKFLOW.read_text(encoding="utf-8"))

    def test_a_build_that_fails_shows_its_output(self) -> None:
        done = sweep(EXTRA_CONF_FILE="/no/such.conf")
        self.assertEqual((done.returncode, done.stdout), (EXIT_NOT_TESTED, ""))
        self.assertIn("/no/such.conf", done.stderr)


if __name__ == "__main__":
    unittest.main()
