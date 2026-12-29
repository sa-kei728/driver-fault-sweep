"""Fails each transfer of each scenario, one in each run, and collects what happened.

docs/specs/F02-sweep.md describes the behavior. Nothing here says whether the driver did well.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from driver_fault_sweep.program import Ending, Run, Scenario, Transfer, Unfinished, run


class Outcome(Enum):
    """How the run of one pair went."""

    FINISHED = "finished"
    KILLED = "killed"
    CRASHED = "crashed"
    # The run never came to the transfer, so it says nothing about the driver.
    NOT_FAILED = "not failed"


class Status(Enum):
    """What came out of one scenario."""

    SWEPT = "swept"
    NOTHING_TO_FAIL = "nothing to fail"
    # Without any fault the driver did not do what it should, so a fault would show nothing.
    NOT_READY = "not ready"


@dataclass(frozen=True)
class Pair:
    """One scenario with one transfer that fails. There is a run only if the program came to its end."""

    scenario: str
    number: int
    outcome: Outcome
    transfers: tuple[Transfer, ...]
    run: Run | None
    reason: str = ""


@dataclass(frozen=True)
class Result:
    """The baseline is the run in which nothing fails."""

    scenario: str
    status: Status
    baseline: Run | None
    pairs: tuple[Pair, ...] = ()
    reason: str = ""


OUTCOMES = {Ending.KILLED: Outcome.KILLED, Ending.CRASHED: Outcome.CRASHED}


def try_pair(program: Path, scenario: str, number: int) -> Pair:
    try:
        done = run(program, scenario, fail=number)
    except Unfinished as stop:
        pair = Pair(scenario, number, OUTCOMES[stop.ending], stop.transfers, None, str(stop))
    else:
        pair = Pair(scenario, number, Outcome.FINISHED, done.transfers, done)
    if any(transfer.number == number for transfer in pair.transfers):
        return pair
    reason = f"The operation ended before transfer {number}. {pair.reason}".rstrip()
    return Pair(scenario, number, Outcome.NOT_FAILED, pair.transfers, pair.run, reason)


def problem(baseline: Run, scenario: Scenario) -> str:
    """What is wrong with a run in which nothing failed, or nothing."""
    if baseline.result:
        return f"Without a fault, the operation returned {baseline.result}"
    if baseline.after.value_micro != scenario.expected_micro:
        return f"Without a fault, the driver gave {baseline.after.value_micro}, not {scenario.expected_micro}"
    return ""


def sweep_scenario(program: Path, scenario: Scenario) -> Result:
    try:
        baseline = run(program, scenario.name)
    except Unfinished as stop:
        return Result(scenario.name, Status.NOT_READY, None, reason=str(stop))
    if reason := problem(baseline, scenario):
        return Result(scenario.name, Status.NOT_READY, baseline, reason=reason)
    if not baseline.transfers:
        return Result(scenario.name, Status.NOTHING_TO_FAIL, baseline)
    numbers = range(1, len(baseline.transfers) + 1)
    pairs = tuple(try_pair(program, scenario.name, number) for number in numbers)
    return Result(scenario.name, Status.SWEPT, baseline, pairs)


def sweep(program: Path, scenarios: Iterable[Scenario]) -> tuple[Result, ...]:
    return tuple(sweep_scenario(program, scenario) for scenario in scenarios)
