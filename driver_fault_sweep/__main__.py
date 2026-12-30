"""Tries a driver, shows what came out, and ends with 0, 1, or 2: python3 -m driver_fault_sweep PROGRAM [PROGRAM ...]

docs/interfaces/command.md describes the options, the exit codes, and the JSON file.
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from driver_fault_sweep import devices
from driver_fault_sweep.failure_lists import Kind, ListError, check, exempt, load
from driver_fault_sweep.judgement import judge, judge_values, not_tried
from driver_fault_sweep.normal import try_values
from driver_fault_sweep.program import Listing, NormalCheck, ProgramError, Scenario, listing
from driver_fault_sweep.record import as_json
from driver_fault_sweep.report import EXIT_NOT_TESTED, Report, exit_code, table
from driver_fault_sweep.sweep import Result, Status, sweep
from driver_fault_sweep.trials import Trial


def arguments(given: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="driver_fault_sweep", description="Fails each transfer of a driver in turn.")
    parser.add_argument(
        "programs",
        metavar="PROGRAM",
        type=Path,
        nargs="+",
        help="the program that runs the driver on native_sim, once for each way to fill uninitialized variables",
    )
    parser.add_argument("--scenario", metavar="NAME", help="try only this scenario or normal check")
    parser.add_argument("--fail", metavar="K", type=int, help="fail only this transfer of the scenario, counted from 1")
    parser.add_argument("--json", metavar="FILE", type=Path, help="write the results and all transfers to this file")
    parser.add_argument(
        "--exemptions", metavar="FILE", type=Path, help="the failures that are on purpose, with reasons"
    )
    parser.add_argument(
        "--known-problems", metavar="FILE", type=Path, help="the problems already known: fail only at a difference"
    )
    options = parser.parse_args(given)
    if options.fail is not None and options.scenario is None:
        parser.error("--fail needs --scenario")
    return options


def chosen(listed: Listing, name: str | None, fail: int | None) -> tuple[tuple[Scenario, ...], tuple[NormalCheck, ...]]:
    names = [one.name for one in listed.everything()]
    if name is not None and name not in names:
        raise ProgramError(f"There is no scenario {name}, only {', '.join(names)}")
    scenarios = tuple(scenario for scenario in listed.scenarios if name in (None, scenario.name))
    checks = tuple(check for check in listed.normal_checks if name in (None, check.name))
    if fail is not None and checks:
        raise ProgramError(f"{name} is a normal check, so --fail has no transfer to fail")
    return scenarios, checks


def same_driver(programs: Sequence[Path]) -> tuple[tuple[Listing, ...], tuple[devices.Device, ...]]:
    """What the programs list, and their devices. Other differences than the filling would mix two drivers up."""
    listings = tuple(map(listing, programs))
    found = [devices.devices(program) for program in programs]
    for one, there in zip(listings, found):
        devices.check(there, one)
    if len({one.uninitialized for one in listings}) < len(listings):
        raise ProgramError("Two of the programs fill uninitialized variables in the same way")
    alike = [(replace(one, uninitialized=""), there) for one, there in zip(listings, found)]
    if any(one != alike[0] for one in alike):
        raise ProgramError("The programs differ in more than how they fill uninitialized variables")
    return listings, found[0]


def with_checks_of_not_ready(
    listed: Listing, checks: tuple[NormalCheck, ...], swept: Sequence[tuple[Result, ...]]
) -> tuple[NormalCheck, ...]:
    """Adds the normal checks of each device with a scenario that did not get ready. They show whether the driver is why."""
    not_ready = {result.scenario for results in swept for result in results if result.status is Status.NOT_READY}
    there = {scenario.device for scenario in listed.scenarios if scenario.name in not_ready}
    return tuple(check for check in listed.normal_checks if check in checks or check.device in there)


def try_driver(options: argparse.Namespace) -> int:
    # Without a folder in its name, the system would look for the program elsewhere.
    programs = [program.resolve() for program in options.programs]
    on_purpose = load(options.exemptions, Kind.EXEMPTIONS) if options.exemptions else ()
    known = load(options.known_problems, Kind.KNOWN_PROBLEMS) if options.known_problems else None
    listings, found = same_driver(programs)
    scenarios, checks = chosen(listings[0], options.scenario, options.fail)
    swept = [sweep(program, scenarios, options.fail) for program in programs]
    checks = with_checks_of_not_ready(listings[0], checks, swept)
    trials = []
    for program, listed, results in zip(programs, listings, swept):
        check(options.exemptions, on_purpose, listed, results)
        check(options.known_problems, known or (), listed, results)
        judged = exempt(on_purpose, judge(scenarios, results))
        values = judge_values(checks, try_values(program, checks))
        trials.append(Trial(listed.uninitialized, not_tried(results, listed, values), judged, values))
    report = Report(listings[0], found, tuple(trials), on_purpose, known)
    print(table(report))
    if options.json:
        options.json.write_text(json.dumps(as_json(report), indent=2) + "\n", encoding="utf-8")
    return exit_code(report)


def main(given: Sequence[str] | None = None) -> int:
    options = arguments(given)
    try:
        return try_driver(options)
    except (ProgramError, devices.DeviceError, ListError, OSError) as problem:
        print(problem, file=sys.stderr)
    except Exception:  # noqa: BLE001
        # Python would end with 1, which means that the driver failed.
        traceback.print_exc()
    return EXIT_NOT_TESTED


if __name__ == "__main__":
    sys.exit(main())
