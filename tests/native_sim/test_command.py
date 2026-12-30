"""Tests the command as people and the CI use it: what it shows, what it writes, and how it ends."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from programs import MORE_DEVICES, UNMODIFIED_PATTERN, program

from driver_fault_sweep.devices import DEVICETREE
from driver_fault_sweep.program import run
from driver_fault_sweep.report import EXIT_FAILED, EXIT_NOT_TESTED, EXIT_PASSED

ROOT = Path(__file__).resolve().parent.parent.parent
KNOWN_PROBLEMS = ROOT / "app/known-problems.json"
EXEMPTIONS = ROOT / "app/exemptions.json"
# Its resume hides the error of the second transfer, so one pair of the P3T1755 fails.
BROKEN = "ignores_resume_error"
# It reads the temperature once more, so the error return of these two pairs fails.
RETRIES = "retries"
ON_PURPOSE = tuple(
    {
        "scenario": scenario,
        "number": number,
        "transfer": f"{address} read 2 bytes, first byte 0x00",
        "item": "error_return",
        "reason": f"{scenario} reads once more on purpose",
    }
    for scenario, number, address in (("SC-1", 1, "0x48"), ("SC-2", 2, "0x49"))
)

ALL_DEVICES = "adt7420@4a, at24@50, mcp7940n@6f, p3t1755@48, p3t1755@49, sb-tsi@4c"
# This one shows only when uninitialized variables are not 0.
ONLY_PATTERN = "SC-9"


def known_problems() -> list[dict[str, Any]]:
    return list(json.loads(KNOWN_PROBLEMS.read_text(encoding="utf-8"))["known_problems"])


def exemptions() -> list[dict[str, Any]]:
    return list(json.loads(EXEMPTIONS.read_text(encoding="utf-8"))["exemptions"])


def command(*arguments: object) -> "subprocess.CompletedProcess[str]":
    given = [sys.executable, "-m", "driver_fault_sweep", *map(str, arguments)]
    return subprocess.run(given, cwd=ROOT, check=False, capture_output=True, text=True)


class Command(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "results.json"
        self.exemptions = Path(folder.name) / "exemptions.json"
        # So that only what these tests break decides about the exit code.
        shown = [problem for problem in known_problems() if problem["scenario"] != ONLY_PATTERN]
        self.known = ("--exemptions", EXEMPTIONS, "--known-problems", self.list_of(shown))

    def list_of(self, entries: Sequence[object]) -> Path:
        file = self.file.parent / "known.json"
        file.write_text(json.dumps({"known_problems": entries}), encoding="utf-8")
        return file

    def written(self) -> Any:
        return json.loads(self.file.read_text(encoding="utf-8"))

    def with_exemptions(self, *entries: object) -> "subprocess.CompletedProcess[str]":
        self.exemptions.write_text(json.dumps({"exemptions": [*entries, *exemptions()]}), encoding="utf-8")
        return command(program(RETRIES), *self.known, "--exemptions", self.exemptions, "--json", self.file)

    def with_known_problems(self, *entries: object) -> "subprocess.CompletedProcess[str]":
        return command(program(), "--scenario=SC-8", "--known-problems", self.list_of(entries))

    # Covers: F04-1, F04-3
    def test_a_failed_pair_shows_what_to_look_at(self) -> None:
        done = command(program(BROKEN))
        self.assertEqual((done.returncode, done.stderr), (EXIT_FAILED, ""))
        [line] = [line for line in done.stdout.splitlines() if line.startswith("SC-4") and "FAILED" in line]
        shown = [
            "SC-4",
            "2",
            "0x49 write 1 byte, first byte 0x01",
            "0",
            "FAILED",
            "FAILED",
            "passed",
            "passed",
            "-",
            "zero",
        ]
        reason = "The operation returned 0, which is no error, and the value is right. The operation left 0x00 at the address 0x01"
        self.assertRegex(line, "^" + "  +".join([*shown, reason]))

    # Covers: F04-2
    def test_the_file_has_the_same_judgements_and_all_transfers(self) -> None:
        done = command(program(BROKEN), "--json", self.file)
        rows = {tuple(line.split()[:2]): line for line in done.stdout.splitlines() if line.startswith("SC-")}
        pairs = [(scenario["name"], pair) for scenario in self.written()["scenarios"] for pair in scenario["pairs"]]
        self.assertEqual(len(pairs), 28)
        for scenario, pair in pairs:
            with self.subTest(scenario=scenario, number=pair["number"]):
                row = rows[scenario, str(pair["number"])]
                [build] = pair["builds"]
                verdicts = [judgement["verdict"] for judgement in build["judgements"].values()]
                self.assertRegex(row.lower(), "  +".join(verdicts))
                self.assertEqual(pair["verdict"] == "failed", "FAILED" in row)
                transfers = run(program(BROKEN), scenario, fail=pair["number"]).transfers
                self.assertEqual(build["run"]["transfers"], [vars(transfer) for transfer in transfers])

    # Covers: F04-3, F04-4, F04-7
    def test_the_conditions_are_in_the_table_and_in_the_file(self) -> None:
        done = command(program(), "--json", self.file, *self.known)
        self.assertEqual((done.returncode, done.stderr), (EXIT_PASSED, ""))
        title = done.stdout.splitlines()[0]
        conditions = "native_sim/native/64, Zephyr 4.5.1, uninitialized variables: zero"
        self.assertEqual(title, f"{ALL_DEVICES} on {conditions}")
        written = self.written()
        self.assertEqual(
            (written["zephyr"], written["board"], written["builds"]), ("4.5.1", "native_sim/native/64", ["zero"])
        )
        devices = {scenario["device"] for scenario in written["scenarios"]}
        self.assertEqual(devices, set(ALL_DEVICES.split(", ")))
        [parts] = [part.splitlines()[1:] for part in done.stdout.split("\n\n") if part.startswith("Part ")]
        self.assertEqual([row.split()[0] for row in parts[:5]], ["p3t1755", "adt7420", "sb-tsi", "mcp7940n", "at24"])

    # Covers: F04-8, F04-9
    def test_both_kinds_of_pairs_are_in_one_table_and_counted_apart(self) -> None:
        shown = command(program()).stdout
        [rows] = [part.splitlines()[1:] for part in shown.split("\n\n") if part.startswith("Scenario ")]
        for names, verdicts in (
            (("SC-1", "SC-2", "SC-4"), "passed  +passed  +passed  +passed  +-  +-"),
            (("NC-1",), "0  +-  +-  +-  +-  +passed  +-"),
            (("NC-6",), "0  +-  +-  +-  +-  +passed  +-"),
        ):
            found = [row for row in rows if row.split()[0] in names]
            with self.subTest(names):
                self.assertEqual(len(found), 5)
                for row in found:
                    self.assertRegex(row, f"{verdicts} *$")
        self.assertRegex(shown, r"\np3t1755  +5 of 5 passed  +10 of 10 passed\n")

    def test_a_normal_check_can_be_tried_alone(self) -> None:
        done = command(program("drops_sign"), "--scenario=NC-1", "--json", self.file)
        self.assertEqual((done.returncode, done.stderr), (EXIT_FAILED, ""))
        self.assertEqual(done.stdout.splitlines()[0].split(" on ")[0], "p3t1755@48")
        self.assertIn("Pairs with a failed transfer: 0,", done.stdout)
        self.assertIn("Pairs of normal checks: 5, of which 3 passed, 2 failed, 0 not ready", done.stdout)
        [check] = self.written()["normal_checks"]
        self.assertEqual((check["name"], self.written()["scenarios"]), ("NC-1", []))
        self.assertEqual(
            [pair["verdict"] for pair in check["pairs"]], ["failed", "failed", "passed", "passed", "passed"]
        )

    # Covers: F02-11, F04-10
    def test_what_the_driver_kept_from_a_try_is_its_failure(self) -> None:
        for arguments, tried in (((), ["SC-1"]), (("--scenario=SC-2",), [])):
            with self.subTest(arguments):
                done = command(program("wait_5ms"), *arguments, *self.known, "--json", self.file)
                self.assertEqual((done.returncode, done.stderr), (EXIT_FAILED, ""))
                rows = done.stdout.splitlines()
                found = {name["name"]: name["builds"][0]["status"] for name in self.written()["scenarios"]}
                for name in ("SC-2", "SC-4") if tried else ("SC-2",):
                    self.assertEqual(found[name], "not tried")
                    [row] = [row for row in rows if row.startswith(f"{name} ")]
                    self.assertRegex(row, f"^{name} +- .*NOT TRIED.* NC-6 failed$")
                for name in tried:
                    self.assertEqual(found[name], "swept")
                    [row] = [row for row in rows if row.startswith(f"{name} ")]
                    self.assertRegex(row, f"^{name} +1 .* passed  +passed  +passed  +passed  +-  +- *$")

    # Covers: F02-9, F04-6, F06-4
    def test_a_problem_of_one_build_fails_the_pair_and_names_the_build(self) -> None:
        both = (program(), program(UNMODIFIED_PATTERN))
        done = command(*both, "--exemptions", EXEMPTIONS, "--json", self.file, "--known-problems", KNOWN_PROBLEMS)
        self.assertEqual((done.returncode, done.stderr), (EXIT_PASSED, ""))
        for scenario, build in (("SC-9", "pattern"), ("SC-10", "zero")):
            with self.subTest(scenario):
                [row] = [row for row in done.stdout.splitlines() if row.startswith(f"{scenario} ") and "FAILED" in row]
                self.assertRegex(row, f"^{scenario} +1 .* FAILED +FAILED +passed +FAILED +- +{build} +The operation")
                [found] = [found for found in self.written()["scenarios"] if found["name"] == scenario]
                self.assertEqual([pair["failed_in"] for pair in found["pairs"]], [[build], []])
        # Without the list, the same is a failure.
        self.assertEqual(command(*both, "--exemptions", EXEMPTIONS).returncode, EXIT_FAILED)

    def test_the_program_leaves_no_file_where_it_runs(self) -> None:
        folder = self.file.parent
        before = set(folder.iterdir())
        done = subprocess.run([program(), "--scenario=SC-14"], cwd=folder, check=False, capture_output=True, text=True)
        self.assertIn('"event":"checked"', done.stdout)
        self.assertEqual(set(folder.iterdir()), before)

    def test_programs_that_do_not_belong_together_are_not_tried(self) -> None:
        for first, second, expected in (
            (program(), program(), "Two of the programs fill uninitialized variables in the same way"),
            (program(UNMODIFIED_PATTERN), program(MORE_DEVICES), "The programs differ in more than how they fill"),
        ):
            with self.subTest(expected):
                done = command(first, second)
                self.assertEqual((done.returncode, done.stdout), (EXIT_NOT_TESTED, ""))
                self.assertIn(expected, done.stderr)

    # Covers: F05-1
    def test_the_devices_of_the_devicetree_are_listed(self) -> None:
        lines = command(program(), "--json", self.file).stdout.splitlines()
        self.assertRegex(lines[3], "^p3t1755@48 +0x48 +SC-1, SC-3 +NC-1$")
        self.assertRegex(lines[4], "^p3t1755@49 +0x49 +SC-2, SC-4 +NC-6$")
        self.assertRegex(lines[5], "^adt7420@4a +0x4a +SC-5, SC-6, SC-7 +NC-2$")
        self.assertRegex(lines[6], "^sb-tsi@4c +0x4c +SC-8 +NC-3$")
        self.assertRegex(lines[7], "^mcp7940n@6f +0x6f +SC-9, SC-10, SC-11, SC-12 +NC-4$")
        self.assertRegex(lines[8], "^at24@50 +0x50 +SC-13, SC-14 +NC-5$")
        self.assertEqual(lines[9], "")
        listed = [(device["name"], device["address"]) for device in self.written()["devices"]]
        expected = [("p3t1755@48", 0x48), ("p3t1755@49", 0x49), ("adt7420@4a", 0x4A), ("sb-tsi@4c", 0x4C)]
        self.assertEqual(listed, [*expected, ("mcp7940n@6f", 0x6F), ("at24@50", 0x50)])

    # Covers: F05-2
    def test_a_device_without_a_scenario_is_not_supported_and_changes_nothing_else(self) -> None:
        command(program(), "--json", self.file, *self.known)
        alone = self.written()["scenarios"]
        done = command(program(MORE_DEVICES), "--json", self.file, *self.known)
        self.assertEqual((done.returncode, done.stderr), (EXIT_PASSED, ""))
        self.assertRegex(done.stdout, r"\nbmi160@68 +0x68 +not supported +-\n")
        self.assertEqual(self.written()["scenarios"], alone)

    # Covers: F05-3
    def test_a_build_without_its_devicetree_is_not_tried(self) -> None:
        # The program itself still works, so only the devicetree can be the reason.
        copy = self.file.parent / "zephyr" / "zephyr.exe"
        copy.parent.mkdir()
        shutil.copy2(program(), copy)
        done = command(copy)
        self.assertEqual((done.returncode, done.stdout), (EXIT_NOT_TESTED, ""))
        self.assertIn(f"{DEVICETREE} cannot be read: FileNotFoundError", done.stderr)

    # Covers: F04-5
    def test_one_pair_alone_gives_the_same_as_among_all(self) -> None:
        for broken_driver, code in (("unmodified", EXIT_PASSED), ("ignores_read_error", EXIT_FAILED)):
            with self.subTest(broken_driver):
                command(program(broken_driver), "--json", self.file)
                [among_all] = [scenario for scenario in self.written()["scenarios"] if scenario["name"] == "SC-2"]
                done = command(program(broken_driver), "--scenario=SC-2", "--fail=2", "--json", self.file)
                [alone] = self.written()["scenarios"]
                self.assertEqual(alone["pairs"], among_all["pairs"][1:])
                self.assertEqual(done.returncode, code)

    # Covers: F04-3
    def test_what_cannot_be_tried_ends_with_its_own_code(self) -> None:
        for name, arguments, expected in (
            ("a transfer that never comes", ["--scenario=SC-2", "--fail=3"], "TEST ERROR"),
            ("a transfer of a scenario without any", ["--scenario=SC-3", "--fail=1"], "TEST ERROR"),
            ("only a scenario without transfers", ["--scenario=SC-3"], "nothing to fail"),
            ("no such scenario", ["--scenario=SC-99"], "There is no scenario SC-99"),
            ("a transfer of a normal check", ["--scenario=NC-1", "--fail=1"], "NC-1 is a normal check"),
            ("a transfer before the first", ["--scenario=SC-2", "--fail=0"], "Transfers count from 1"),
            ("a transfer of no scenario", ["--fail=1"], "--fail needs --scenario"),
        ):
            with self.subTest(name):
                done = command(program(), *arguments)
                self.assertEqual(done.returncode, EXIT_NOT_TESTED)
                self.assertIn(expected, done.stdout + done.stderr)

    # Covers: F04-3
    def test_a_program_that_is_missing_or_another_one_is_no_failure_of_the_driver(self) -> None:
        for name in ("/no/such/program", sys.executable, "/bin/true"):
            with self.subTest(name):
                done = command(name)
                self.assertEqual((done.returncode, done.stdout), (EXIT_NOT_TESTED, ""))
                self.assertNotEqual(done.stderr, "")

    # Covers: F04-3
    def test_the_table_is_there_when_the_file_cannot_be_written(self) -> None:
        done = command(program(), "--json", self.file / "in a folder that is missing")
        self.assertEqual(done.returncode, EXIT_NOT_TESTED)
        self.assertIn("Pairs with a failed transfer: 28, of which 22 passed", done.stdout)
        self.assertIn(self.file.name, done.stderr)

    # Covers: F03-9
    def test_what_is_on_purpose_does_not_count(self) -> None:
        self.assertEqual(command(program(RETRIES), *self.known).returncode, EXIT_FAILED)
        done = self.with_exemptions(*ON_PURPOSE)
        self.assertEqual((done.returncode, done.stderr), (EXIT_PASSED, ""))
        pairs = {
            (found["name"], pair["number"]): pair for found in self.written()["scenarios"] for pair in found["pairs"]
        }
        for entry in ON_PURPOSE:
            judgements = pairs[entry["scenario"], entry["number"]]["builds"][0]["judgements"]
            verdicts = {item: judgement["verdict"] for item, judgement in judgements.items()}
            passed = dict.fromkeys(("recovery", "time", "remaining_value"), "passed")
            self.assertEqual(verdicts, {"error_return": "exempt", **passed})

    # Covers: F03-10, F03-11
    def test_an_exemption_that_is_wrong_is_no_failure_of_the_driver(self) -> None:
        first, second = ON_PURPOSE
        for name, wrong, expected in (
            ("no reason", {**second, "reason": ""}, "Exemption 2 (scenario SC-2, number 2, item error_return)"),
            ("another transfer", {**second, "transfer": first["transfer"]}, "SC-2, k=2, error return does not fit"),
        ):
            with self.subTest(name):
                done = self.with_exemptions(first, wrong)
                self.assertEqual((done.returncode, done.stdout), (EXIT_NOT_TESTED, ""))
                self.assertIn(expected, done.stderr)
                self.assertNotIn("SC-1", done.stderr)

    # Covers: F03-12
    def test_one_exemption_is_counted_with_its_reason(self) -> None:
        done = self.with_exemptions(ON_PURPOSE[0])
        self.assertEqual(done.returncode, EXIT_FAILED)
        reason = "SC-1, k=1, error return: SC-1 reads once more on purpose"
        self.assertIn(f"\n\nExemptions used: 5\n{reason}\n", done.stdout)

    # Covers: F03-20
    def test_the_retries_of_the_at24_pass_with_the_exemptions_of_the_repository(self) -> None:
        both = (program(), program(UNMODIFIED_PATTERN))
        for scenario, count in (("SC-13", 3), ("SC-14", 1)):
            with self.subTest(scenario):
                chosen = (*both, f"--scenario={scenario}", "--json", self.file)
                self.assertEqual(command(*chosen).returncode, EXIT_FAILED)
                self.assertEqual(command(*chosen, "--exemptions", EXEMPTIONS).returncode, EXIT_PASSED)
                [found] = self.written()["scenarios"]
                self.assertEqual([pair["verdict"] for pair in found["pairs"]], ["passed"] * count)
        shown = command(*both, "--exemptions", EXEMPTIONS, "--known-problems", KNOWN_PROBLEMS)
        self.assertEqual(shown.returncode, EXIT_PASSED)
        used = [f"{entry['scenario']}, k={entry['number']}, error return: {entry['reason']}" for entry in exemptions()]
        self.assertEqual(len(used), 4)
        self.assertIn("\n\n" + "\n".join(["Exemptions used: 4", *used]) + "\n\n", shown.stdout)
        self.assertRegex(shown.stdout, r"\nat24  +4 of 4 passed  +4 of 4 passed\n")

    # Covers: F06-4
    def test_a_difference_to_the_known_problems_fails(self) -> None:
        [problem] = [known for known in known_problems() if known["scenario"] == "SC-8"]
        gone = {**problem, "item": "time"}
        for name, entries, code, expected in (
            ("the same", [problem], EXIT_PASSED, "Known problems found: 1\nSC-8, k=2, remaining value: "),
            ("one removed", [], EXIT_FAILED, "NEW problems, not in the list: 1\nSC-8, k=2, remaining value, in zero: "),
            ("one added", [problem, gone], EXIT_FAILED, "Known problems NOT FOUND: 1\nSC-8, k=2, time: "),
            ("another transfer", [{**problem, "number": 1}], EXIT_NOT_TESTED, "SC-8, k=1, remaining value does not"),
        ):
            with self.subTest(name):
                done = self.with_known_problems(*entries)
                self.assertEqual(done.returncode, code)
                self.assertIn(expected, done.stdout + done.stderr)
        self.assertEqual(command(program()).returncode, EXIT_FAILED)


if __name__ == "__main__":
    unittest.main()
