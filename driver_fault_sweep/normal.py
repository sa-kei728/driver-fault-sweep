"""Reads each value of each normal check, one in each run, without a failed transfer, and collects what happened.

docs/specs/F02-sweep.md describes the behavior. Nothing here says whether the driver did well.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from driver_fault_sweep.program import NormalCheck, Unfinished, ValueRun, parse_value, run_value
from driver_fault_sweep.sweep import OUTCOMES, Outcome


@dataclass(frozen=True)
class ValuePair:
    """One normal check with one of its values. The run ends early if the program was killed or crashed."""

    check: str
    number: int
    value_micro: int
    outcome: Outcome
    run: ValueRun
    reason: str = ""


def try_value(program: Path, check: NormalCheck, number: int) -> ValuePair:
    value = check.values_micro[number - 1]
    try:
        done = run_value(program, check.name, number)
    except Unfinished as stop:
        run = parse_value(stop.output)
        outcome = Outcome.NOT_SET if run.set_micro is None else OUTCOMES[stop.ending]
        return ValuePair(check.name, number, value, outcome, run, str(stop))
    return ValuePair(check.name, number, value, Outcome.FINISHED, done)


def try_values(program: Path, checks: Iterable[NormalCheck]) -> tuple[ValuePair, ...]:
    return tuple(
        try_value(program, check, number) for check in checks for number in range(1, len(check.values_micro) + 1)
    )
