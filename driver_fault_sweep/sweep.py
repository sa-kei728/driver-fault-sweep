"""Fails each transfer of each scenario, one in each run, and collects what happened.

docs/specs/F02-sweep.md describes the behavior. Nothing here says whether the driver did well.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from driver_fault_sweep.program import Ending, Run, Scenario, Unfinished, parse, run


class Outcome(Enum):
    """How the run of one pair went."""

    FINISHED = "finished"
    KILLED = "killed"
    CRASHED = "crashed"
    # The run never came to the transfer, so it says nothing about the driver.
    NOT_FAILED = "not failed"
    # The emulator did not take the value of a normal check, which says nothing about the driver either.
    NOT_SET = "not set"


class Status(Enum):
    """What came out of one scenario."""

    SWEPT = "swept"
    NOTHING_TO_FAIL = "nothing to fail"
    # Without any fault the driver did not do what it should, so a fault would show nothing.
    NOT_READY = "not ready"


@dataclass(frozen=True)
class Pair:
    """One scenario with one transfer that fails. The run ends early if the program was killed or crashed."""

    scenario: str
    number: int
    outcome: Outcome
    run: Run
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
        pair = Pair(scenario, number, OUTCOMES[stop.ending], parse(stop.output), str(stop))
    else:
        pair = Pair(scenario, number, Outcome.FINISHED, done)
    if any(transfer.number == number for transfer in pair.run.transfers):
        return pair
    reason = f"The operation ended before transfer {number}. {pair.reason}".rstrip()
    return Pair(scenario, number, Outcome.NOT_FAILED, pair.run, reason)


def problem(baseline: Run, scenario: Scenario) -> str:
    """What is wrong with a run in which nothing failed, or nothing."""
    operated, checked = baseline.operated, baseline.checked
    if operated is None or checked is None:
        return "Without a fault, the program did not come to its end"
    steps = (
        ("operation", operated.result, operated.after.value_micro, scenario.expected_micro),
        ("reading after it", checked.result, checked.value_micro, scenario.checked_micro),
    )
    for step, result, value, expected in steps:
        if result:
            return f"Without a fault, the {step} returned {result}"
        if value != expected:
            return f"Without a fault, the driver gave {value}, not {expected}, after the {step}"
    return ""


def sweep_scenario(program: Path, scenario: Scenario, number: int | None = None) -> Result:
    """Fails each transfer in turn, or only the one with this number."""
    try:
        baseline = run(program, scenario.name)
    except Unfinished as stop:
        return Result(scenario.name, Status.NOT_READY, None, reason=str(stop))
    if reason := problem(baseline, scenario):
        return Result(scenario.name, Status.NOT_READY, baseline, reason=reason)
    # Whoever asks for one transfer has to learn that it never came, so this is not for them.
    if number is None and not baseline.transfers:
        return Result(scenario.name, Status.NOTHING_TO_FAIL, baseline)
    numbers = range(1, len(baseline.transfers) + 1) if number is None else [number]
    pairs = tuple(try_pair(program, scenario.name, number) for number in numbers)
    return Result(scenario.name, Status.SWEPT, baseline, pairs)


def sweep(program: Path, scenarios: Iterable[Scenario], number: int | None = None) -> tuple[Result, ...]:
    return tuple(sweep_scenario(program, scenario, number) for scenario in scenarios)
