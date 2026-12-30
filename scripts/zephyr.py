"""Prepares Zephyr, tries its drivers with this tool on native_sim, and runs the tests of both.

Run it on Ubuntu 24.04, in any folder:
  python3 scripts/zephyr.py setup              # once, into a new folder
  python3 scripts/zephyr.py sweep              # builds, fails each transfer in turn, and shows the results
  python3 scripts/zephyr.py handwritten-tests
  python3 scripts/zephyr.py tool-tests
None of them needs administrator rights. docs/development.md lists the packages that have to be there first.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ZEPHYR_URL = "https://github.com/zephyrproject-rtos/zephyr"
ZEPHYR_VERSION = "v4.5.1"
WEST_VERSION = "1.5.0"
BOARD = "native_sim/native/64"
TEST = "tests/drivers/sensor/p3t1755"
# Zephyr finds this file by itself only for the 32-bit board.
OVERLAY = "boards/native_sim.overlay"
TEST_CASES = 11
WORKSPACE = Path.home() / "driver-fault-sweep-zephyr"
ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "build"
# The same as the tool uses. With 1, a CI would blame the driver.
NOT_TESTED = 2


def environment(workspace: Path) -> dict[str, str]:
    """The tools of the workspace come first, and the compiler of Ubuntu builds, without the Zephyr SDK."""
    path = f"{workspace / '.venv/bin'}{os.pathsep}{os.environ['PATH']}"
    return {
        **os.environ,
        "PATH": path,
        "ZEPHYR_BASE": str(workspace / "zephyr"),
        "ZEPHYR_TOOLCHAIN_VARIANT": "host",
    }


def setup(workspace: Path) -> int:
    if workspace.exists():
        print(f"{workspace} exists already. Nothing was changed. Name another folder, or remove this one first.")
        return 1
    subprocess.run([sys.executable, "-m", "venv", str(workspace / ".venv")], check=True)
    python = str(workspace / ".venv/bin/python")
    west = [python, "-m", "west"]
    clone = ["init", "-m", ZEPHYR_URL, "--mr", ZEPHYR_VERSION, "--clone-opt=--depth=1", str(workspace)]
    subprocess.run([python, "-m", "pip", "install", "--quiet", f"west=={WEST_VERSION}"], check=True)
    subprocess.run([*west, *clone], check=True)
    # native_sim needs no other project of the manifest, and all of them take several gigabytes.
    subprocess.run([*west, "config", "manifest.project-filter", "--", "-.*"], cwd=workspace, check=True)
    subprocess.run([*west, "packages", "pip", "--install", "--", "--quiet"], cwd=workspace, check=True)
    print(f"Zephyr {ZEPHYR_VERSION} is ready in {workspace}")
    return 0


def judge(report: dict[str, Any]) -> list[str]:
    """What is wrong with a report of Twister, which also calls a run without any test a success."""
    version = report["environment"]["zephyr_version"]
    problems = [] if version == ZEPHYR_VERSION else [f"Zephyr is {version}, but has to be {ZEPHYR_VERSION}"]
    suites = report["testsuites"]
    problems += [f"it ran on {suite['platform']}, not on {BOARD}" for suite in suites if suite["platform"] != BOARD]
    cases = [case for suite in suites for case in suite.get("testcases", [])]
    problems += [f"{case['identifier']}: {case['status']}" for case in cases if case["status"] != "passed"]
    passed = len({case["identifier"] for case in cases if case["status"] == "passed"})
    if passed != TEST_CASES:
        problems.append(f"{passed} tests passed, but it has to be {TEST_CASES}")
    return problems


def handwritten_tests(workspace: Path, output: Path) -> int:
    zephyr = workspace / "zephyr"
    folder = output / "handwritten-tests"
    report = folder / "twister.json"
    # An old report must not pass for the result of this run.
    report.unlink(missing_ok=True)
    twister = [str(workspace / ".venv/bin/python"), "-m", "west", "twister", "--testsuite-root", str(zephyr / TEST)]
    options = ["--platform", BOARD, "--force-platform", "--extra-args", f"EXTRA_DTC_OVERLAY_FILE={OVERLAY}"]
    place = ["--outdir", str(folder), "--clobber-output", "--inline-logs"]
    command = [*twister, *options, *place]
    code = subprocess.run(command, cwd=workspace, env=environment(workspace), check=False).returncode
    problems = [f"Twister ended with the exit code {code}"] if code else []
    problems += judge(json.loads(report.read_text(encoding="utf-8"))) if report.exists() else ["there is no report"]
    status = ["git", "-C", str(zephyr), "status", "--porcelain"]
    changes = subprocess.run(status, check=True, capture_output=True, text=True).stdout
    problems += [f"changed in the source of Zephyr: {line}" for line in changes.splitlines()]
    for problem in problems:
        print(problem)
    print(f"{len(problems)} problems" if problems else f"All {TEST_CASES} handwritten tests passed on {BOARD}")
    return 1 if problems else 0


def tool_tests(workspace: Path, output: Path) -> int:
    settings = {**environment(workspace), "DRIVER_FAULT_SWEEP_BUILD": str(output / "tool-tests")}
    command = [sys.executable, "-m", "unittest", "discover", "-v", "-s", "tests/native_sim"]
    return subprocess.run(command, cwd=ROOT, env=settings, check=False).returncode


def sweep(workspace: Path, output: Path, options: Sequence[str]) -> int:
    """Builds the program with the drivers of Zephyr as they are, and gives it to the tool, with the options of the tool."""
    # Python looks only in the folder of this script by itself.
    sys.path.insert(0, str(ROOT))
    from driver_fault_sweep.__main__ import main as try_driver
    from driver_fault_sweep.program import FILLS, ProgramError, build

    def built(uninitialized: str) -> Path:
        return build(output / f"sweep-{uninitialized}", environment(workspace), uninitialized)

    print(f"Building in {output}, once for each way to fill uninitialized variables", file=sys.stderr)
    try:
        with ThreadPoolExecutor() as pool:
            programs = list(pool.map(built, FILLS))
    except (ProgramError, OSError) as problem:
        print(problem, file=sys.stderr)
        return NOT_TESTED
    return try_driver([*map(str, programs), *options])


def main() -> int:
    more = "sweep also takes the options of the tool, which docs/interfaces/command.md describes"
    # A shortened option could be meant for the tool.
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0], epilog=more, allow_abbrev=False)
    parser.add_argument("command", choices=["setup", "sweep", "handwritten-tests", "tool-tests"])
    parser.add_argument("--workspace", type=Path, default=WORKSPACE, help="folder of Zephyr (default: %(default)s)")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="folder of the builds (default: %(default)s)")
    options, others = parser.parse_known_args()
    if others and options.command != "sweep":
        parser.error(f"unrecognized arguments: {' '.join(others)}")
    if missing := [tool for tool in ("git", "cmake", "ninja", "gcc", "dtc") if not shutil.which(tool)]:
        print(f"Not installed: {', '.join(missing)}. See docs/development.md.", file=sys.stderr)
        return NOT_TESTED
    workspace = options.workspace.resolve()
    if options.command == "setup":
        return setup(workspace)
    if not (workspace / "zephyr" / TEST).is_dir():
        print(f"{workspace} has no Zephyr with {TEST}. Run the setup first.", file=sys.stderr)
        return NOT_TESTED
    if options.command == "sweep":
        return sweep(workspace, options.output.resolve(), others)
    run = handwritten_tests if options.command == "handwritten-tests" else tool_tests
    return run(workspace, options.output.resolve())


if __name__ == "__main__":
    sys.exit(main())
