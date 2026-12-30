"""Tries each value or range of each normal check, one in each run, without a failed transfer, and collects what happened.

docs/specs/F02-sweep.md describes the behavior. Nothing here says whether the driver did well.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from driver_fault_sweep.program import NormalCheck, Span, Unfinished, ValueRun, in_units, parse_value, run_value
from driver_fault_sweep.sweep import OUTCOMES, Outcome


@dataclass(frozen=True)
class ValuePair:
    """One normal check with one of its values or ranges. The run ends early if the program was killed or crashed."""

    check: str
    number: int
    value_micro: int | None
    outcome: Outcome
    run: ValueRun
    reason: str = ""
    span: Span | None = None

    def tried(self) -> str:
        """The value or the range, for people."""
        if self.span is not None:
            return f"{self.span.length} byte{'' if self.span.length == 1 else 's'} at the offset {self.span.offset}"
        return "" if self.value_micro is None else f"value {in_units(self.value_micro)}"


def try_value(program: Path, check: NormalCheck, number: int) -> ValuePair:
    value = None if check.ranges else check.values_micro[number - 1]
    span = check.ranges[number - 1] if check.ranges else None
    try:
        done = run_value(program, check.name, number)
    except Unfinished as stop:
        run = parse_value(stop.output)
        outcome = Outcome.NOT_SET if run.was_set is None else OUTCOMES[stop.ending]
        return ValuePair(check.name, number, value, outcome, run, str(stop), span)
    return ValuePair(check.name, number, value, Outcome.FINISHED, done, span=span)


def try_values(program: Path, checks: Iterable[NormalCheck]) -> tuple[ValuePair, ...]:
    return tuple(
        try_value(program, check, number)
        for check in checks
        for number in range(1, len(check.values_micro) + len(check.ranges) + 1)
    )
