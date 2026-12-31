"""Fails each transfer of each scenario, one in each run, and collects what happened.

docs/specs/F02-sweep.md describes the behavior. Nothing here says whether the driver did well.
"""

from __future__ import annotations

import errno
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from driver_fault_sweep.program import (
    Conversion,
    Ending,
    Run,
    Scenario,
    Snapshot,
    Unfinished,
    by_address,
    in_ms,
    parse,
    run,
)


class Outcome(Enum):
    """How the run of one pair went."""

    FINISHED = "finished"
    KILLED = "killed"
    CRASHED = "crashed"
    # The run never came to the transfer, or the transfer did not fail, so it says nothing about the driver.
    NOT_FAILED = "not failed"
    # The emulator did not take the value of a normal check, which says nothing about the driver either.
    NOT_SET = "not set"


class Status(Enum):
    """What came out of one scenario."""

    SWEPT = "swept"
    NOTHING_TO_FAIL = "nothing to fail"
    # Without any fault the driver did not do what it should, so a fault would show nothing.
    NOT_READY = "not ready"
    # As not ready, but a normal check shows that the driver is the reason, and not the test.
    NOT_TRIED = "not tried"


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


# What the program fails a transfer with, as docs/interfaces/program.md says.
FAULT = -errno.EIO

OUTCOMES = {Ending.KILLED: Outcome.KILLED, Ending.CRASHED: Outcome.CRASHED}


def try_pair(program: Path, scenario: str, number: int) -> Pair:
    try:
        done = run(program, scenario, fail=number)
    except Unfinished as stop:
        pair = Pair(scenario, number, OUTCOMES[stop.ending], parse(stop.output), str(stop))
    else:
        pair = Pair(scenario, number, Outcome.FINISHED, done)
    if not (problem := why_not_failed(pair)):
        return pair
    return Pair(scenario, number, Outcome.NOT_FAILED, pair.run, f"{problem}. {pair.reason}".rstrip())


def why_not_failed(pair: Pair) -> str:
    """Why the transfer did not fail as it had to, or nothing. A driver that had no fault to handle would look right."""
    results = [transfer.result for transfer in pair.run.transfers if transfer.number == pair.number]
    if not results:
        return f"The operation ended before transfer {pair.number}"
    if results != [FAULT]:
        return f"Transfer {pair.number} had to fail with {FAULT}, but its result was {', '.join(map(str, results))}"
    return ""


def wrong_effect(after: Snapshot, value_micro: int | None, data: str) -> str:
    """How the value or the data differs from what is right, or nothing. An operation that reads no data has none."""
    if after.value_micro != value_micro:
        return f"gave {after.value_micro}, not {value_micro}"
    if data and after.data != data:
        return f"gave the bytes {after.data}, not {data}"
    return ""


def too_early(conversion: Conversion | None) -> str:
    """The conversion that the driver did not wait for, as a sentence after what went wrong, or nothing."""
    if conversion is None or conversion.state == "finished":
        return ""
    if conversion.state == "none":
        return ". No conversion had started when it read the value"
    needs = f"which needs {in_ms(conversion.needs_us)} ms"
    if conversion.state == "stopped":
        return f". Before it read the value, it had stopped the conversion, {needs}"
    return f". It read the value {in_ms(conversion.after_us or 0)} ms after the start of the conversion, {needs}"


def wrong_operation(scenario: Scenario, after: Snapshot) -> str:
    """How what the operation did differs from what is right, or nothing."""
    actual = by_address(after.state)
    for address, byte in by_address(scenario.expected_state).items():
        if actual.get(address) != byte:
            return f"left {in_hex(actual.get(address))} at the address 0x{address:02x}, not {in_hex(byte)}"
    return wrong_effect(after, scenario.expected_micro, scenario.expected_data)


def in_hex(byte: int | None) -> str:
    return "nothing" if byte is None else f"0x{byte:02x}"


def problem(baseline: Run, scenario: Scenario) -> str:
    """What is wrong with a run in which nothing failed, or nothing."""
    operated, checked = baseline.operated, baseline.checked
    if operated is None or checked is None:
        return "Without a fault, the program did not come to its end"
    if operated.result:
        return f"Without a fault, the operation returned {operated.result}"
    if wrong := wrong_operation(scenario, operated.after):
        return f"Without a fault, the driver {wrong}, after the operation{too_early(operated.after.conversion)}"
    if checked.result != scenario.checked_result:
        return f"Without a fault, the check after it returned {checked.result}, not {scenario.checked_result}"
    if wrong := wrong_effect(checked.after, scenario.checked_micro, scenario.checked_data):
        return f"Without a fault, the driver {wrong}, after the check{too_early(checked.after.conversion)}"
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
