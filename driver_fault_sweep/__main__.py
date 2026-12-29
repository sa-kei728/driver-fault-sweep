"""Tries a driver, shows what came out, and ends with 0, 1, or 2: python3 -m driver_fault_sweep PROGRAM

docs/interfaces/command.md describes the options, the exit codes, and the JSON file.
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from collections.abc import Sequence
from pathlib import Path

from driver_fault_sweep import devices, exemptions
from driver_fault_sweep.judgement import judge
from driver_fault_sweep.program import Listing, ProgramError, Scenario, listing
from driver_fault_sweep.report import EXIT_NOT_TESTED, Report, as_json, exit_code, table
from driver_fault_sweep.sweep import sweep


def arguments(given: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="driver_fault_sweep", description="Fails each transfer of a driver in turn.")
    parser.add_argument("program", type=Path, help="the program that runs the driver on native_sim")
    parser.add_argument("--scenario", metavar="NAME", help="try only this scenario")
    parser.add_argument("--fail", metavar="K", type=int, help="fail only this transfer of the scenario, counted from 1")
    parser.add_argument("--json", metavar="FILE", type=Path, help="write the results and all transfers to this file")
    parser.add_argument(
        "--exemptions", metavar="FILE", type=Path, help="the failures that are on purpose, with reasons"
    )
    options = parser.parse_args(given)
    if options.fail is not None and options.scenario is None:
        parser.error("--fail needs --scenario")
    return options


def chosen(listed: Listing, name: str | None) -> tuple[Scenario, ...]:
    names = [scenario.name for scenario in listed.scenarios]
    if name is not None and name not in names:
        raise ProgramError(f"There is no scenario {name}, only {', '.join(names)}")
    return tuple(scenario for scenario in listed.scenarios if name in (None, scenario.name))


def try_driver(options: argparse.Namespace) -> int:
    # Without a folder in its name, the system would look for the program elsewhere.
    program = options.program.resolve()
    on_purpose = exemptions.load(options.exemptions) if options.exemptions else ()
    listed = listing(program)
    found = devices.devices(program)
    devices.check(found, listed)
    scenarios = chosen(listed, options.scenario)
    results = sweep(program, scenarios, options.fail)
    exemptions.check(options.exemptions, on_purpose, listed, results)
    judged = exemptions.exempt(on_purpose, judge(scenarios, results))
    report = Report(listed, found, results, judged, on_purpose)
    print(table(report))
    if options.json:
        options.json.write_text(json.dumps(as_json(report), indent=2) + "\n", encoding="utf-8")
    return exit_code(report)


def main(given: Sequence[str] | None = None) -> int:
    options = arguments(given)
    try:
        return try_driver(options)
    except (ProgramError, devices.DeviceError, exemptions.ExemptionError, OSError) as problem:
        print(problem, file=sys.stderr)
    except Exception:  # noqa: BLE001
        # Python would end with 1, which means that the driver failed.
        traceback.print_exc()
    return EXIT_NOT_TESTED


if __name__ == "__main__":
    sys.exit(main())
