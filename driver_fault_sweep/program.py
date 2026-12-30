"""Builds the program that runs a driver on native_sim, runs it, and reads what it reports.

docs/interfaces/program.md describes the options and the output of the program.
"""

from __future__ import annotations

import json
import re
import signal
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any

SOURCE = Path(__file__).resolve().parent.parent / "app"
BOARD = "native_sim/native/64"
# Everything else in the output is for people. Zephyr starts a line with "@ " too when it panics, so the brace counts.
MARK = "@ "
EVENT = MARK + "{"
# Seconds of real time. A driver in an endless loop stops the time of the simulation, so only this ends it.
TIME_LIMIT = 5
# What the program returns for an option that is missing or wrong.
EXIT_USAGE = 2
# The order of the events in one run. A program that ends early leaves out the last ones.
ORDER = re.compile(r"(prepared (transfer )*(operated (retried )?(checked )?)?)?")
VALUE_ORDER = re.compile(r"(value_set (value_read )?)?")


class ProgramError(Exception):
    """The program could not be built, or it did not report a whole run."""


@dataclass(frozen=True)
class Transfer:
    """One request of the driver to the I2C controller. The length leaves out the first byte that it writes."""

    number: int
    address: int
    direction: str
    first_byte: int | None
    length: int
    result: int


def describe(transfer: Transfer) -> str:
    """One transfer in words. An exemption has the same words, so a change here breaks the lists of the users."""
    size = f"{transfer.length} byte{'' if transfer.length == 1 else 's'}"
    start = "" if transfer.first_byte is None else f", first byte 0x{transfer.first_byte:02x}"
    return f"0x{transfer.address:02x} {transfer.direction} {size}{start}"


@dataclass(frozen=True)
class Snapshot:
    """The value that the driver gives, in millionths, and what it has set in the device."""

    value_micro: int
    state: int


@dataclass(frozen=True)
class Scenario:
    """What the driver gives, in millionths, after the operation and after the check, if nothing fails and it is right.

    An operation that restores the state is done again after an error, and has to leave the same state as without one.
    """

    name: str
    device: str
    expected_micro: int
    restores_state: bool
    checked_micro: int


@dataclass(frozen=True)
class NormalCheck:
    """Values that the driver reads without a fault, in millionths. What it gives may differ by one step."""

    name: str
    device: str
    step_micro: int
    values_micro: tuple[int, ...]


def in_units(micro: int) -> str:
    """A value for people, such as -10.5."""
    return str(Decimal(micro) / 1_000_000)


@dataclass(frozen=True)
class Listing:
    """What a program was built for, and what it can run."""

    zephyr: str
    board: str
    scenarios: tuple[Scenario, ...]
    normal_checks: tuple[NormalCheck, ...] = ()

    def everything(self) -> tuple[Scenario | NormalCheck, ...]:
        return (*self.scenarios, *self.normal_checks)


@dataclass(frozen=True)
class Operated:
    """The operation is over. The duration is in the time of the simulation."""

    result: int
    duration_ms: int
    after: Snapshot


@dataclass(frozen=True)
class Retried:
    """The operation was done again, and no transfer failed."""

    result: int
    state: int


@dataclass(frozen=True)
class Checked:
    """A reading after all of this, of another value than before."""

    result: int
    value_micro: int


@dataclass(frozen=True)
class Run:
    """What the program reported. Without a step, it ended before that step was over, or did not need to try again."""

    before: Snapshot | None = None
    transfers: tuple[Transfer, ...] = ()
    operated: Operated | None = None
    retried: Retried | None = None
    checked: Checked | None = None


@dataclass(frozen=True)
class Reading:
    """What the driver returned and gave for one value of a normal check."""

    result: int
    value_micro: int


@dataclass(frozen=True)
class ValueRun:
    """What the program reported about one value. Without set_micro, the emulator did not take the value."""

    set_micro: int | None = None
    read: Reading | None = None


class Ending(Enum):
    """Why the program ended before the scenario did."""

    KILLED = "killed"
    CRASHED = "crashed"


class Unfinished(ProgramError):
    """The program ended before the scenario did. The output has what was over by then."""

    def __init__(self, ending: Ending, reason: str, output: str) -> None:
        super().__init__(f"{reason}\n{output}".rstrip())
        self.ending = ending
        self.output = output


def checked(command: list[str], environment: Mapping[str, str] | None = None) -> str:
    done = subprocess.run(command, env=environment, check=False, capture_output=True, text=True)
    if done.returncode:
        raise ProgramError(f"{' '.join(command)}\nended with {done.returncode}\n{done.stdout}{done.stderr}")
    return done.stdout


def build(folder: Path, environment: Mapping[str, str], driver_patch: Path | None = None) -> Path:
    """Builds in the folder, and returns the program. The environment has to name Zephyr as ZEPHYR_BASE.

    With a patch, the program gets a changed copy of the driver. The source of Zephyr stays as it is.
    """
    # Always given, because CMake would remember the patch of an earlier build in the folder.
    patch = f"-DDRIVER_PATCH={driver_patch or ''}"
    checked(["cmake", "-GNinja", "-S", str(SOURCE), "-B", str(folder), f"-DBOARD={BOARD}", patch], environment)
    checked(["cmake", "--build", str(folder)], environment)
    return folder / "zephyr" / "zephyr.exe"


def snapshot(event: dict[str, Any]) -> Snapshot:
    return Snapshot(event["value_micro"], event["state"])


def without_name(event: dict[str, Any]) -> dict[str, Any]:
    return {name: value for name, value in event.items() if name != "event"}


def transfer(event: dict[str, Any]) -> Transfer:
    fields = without_name(event)
    if fields["first_byte"] < 0:
        fields["first_byte"] = None
    return Transfer(**fields)


def events(output: str) -> list[dict[str, Any]]:
    """Leaves out a last line without its end, which a program leaves that is stopped while it writes."""
    lines = output.split("\n")[:-1]
    return [json.loads(line[len(MARK) :]) for line in lines if line.startswith(EVENT)]


def ordered(output: str, order: re.Pattern[str]) -> list[dict[str, Any]]:
    found = events(output)
    names = "".join(f"{event['event']} " for event in found)
    if not order.fullmatch(names):
        raise ProgramError(f"The program reported its events in a wrong order, {names}:\n{output}")
    return found


def parse_value(output: str) -> ValueRun:
    """Reads a run of one value that may have ended early."""
    steps = {event["event"]: without_name(event) for event in ordered(output, VALUE_ORDER)}
    was_set, read = steps.get("value_set"), steps.get("value_read")
    return ValueRun(was_set["value_micro"] if was_set else None, Reading(**read) if read else None)


def parse(output: str) -> Run:
    """Reads a run that may have ended early."""
    found = ordered(output, ORDER)
    # Only a transfer can be there more than once.
    steps = {event["event"]: event for event in found}
    before, operated, retried, checked = (steps.get(name) for name in ("prepared", "operated", "retried", "checked"))
    return Run(
        snapshot(before) if before else None,
        tuple(transfer(event) for event in found if event["event"] == "transfer"),
        Operated(operated["result"], operated["duration_ms"], snapshot(operated)) if operated else None,
        Retried(retried["result"], retried["state"]) if retried else None,
        Checked(checked["result"], checked["value_micro"]) if checked else None,
    )


def crash(code: int) -> str:
    """Python gives the number of a signal as a negative code."""
    return f"The program ended with {signal.Signals(-code).name if code < 0 else f'the exit code {code}'}"


def listing(program: Path) -> Listing:
    built, *listed = events(checked([str(program), "--list"]))
    scenarios = [without_name(event) for event in listed if event["event"] == "scenario"]
    checks = [without_name(event) for event in listed if event["event"] == "normal_check"]
    return Listing(
        **without_name(built),
        scenarios=tuple(Scenario(**scenario) for scenario in scenarios),
        normal_checks=tuple(NormalCheck(**{**check, "values_micro": tuple(check["values_micro"])}) for check in checks),
    )


def launch(program: Path, options: list[str]) -> str:
    """Runs the program to its end, and returns its output."""
    command = [str(program), *options]
    both = subprocess.STDOUT
    # A driver that crashes may write anything.
    with subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=both, text=True, encoding="utf-8", errors="replace"
    ) as process:
        try:
            output, _ = process.communicate(timeout=TIME_LIMIT)
        except subprocess.TimeoutExpired:
            # This is SIGKILL. A program in an endless loop does not react to SIGTERM.
            process.kill()
            output, _ = process.communicate()
            raise Unfinished(Ending.KILLED, f"The program was killed after {TIME_LIMIT} seconds", output) from None
    if process.returncode == EXIT_USAGE:
        raise ProgramError(f"{' '.join(command)}\nended with {EXIT_USAGE}\n{output}")
    if process.returncode:
        raise Unfinished(Ending.CRASHED, crash(process.returncode), output)
    return output


def run(program: Path, scenario: str, fail: int | None = None, *, detached: bool = False) -> Run:
    """Runs one scenario. It fails the transfer with this number, or none. Detached, it does not record either."""
    options = [f"--scenario={scenario}"]
    options += [] if fail is None else [f"--fail={fail}"]
    options += ["--detached"] if detached else []
    output = launch(program, options)
    done = parse(output)
    if done.checked is None:
        raise ProgramError(f"The program did not report a whole run:\n{output}")
    return done


def run_value(program: Path, check: str, number: int) -> ValueRun:
    """Reads one value of a normal check, counted from 1."""
    output = launch(program, [f"--scenario={check}", f"--value={number}"])
    done = parse_value(output)
    if done.read is None:
        raise ProgramError(f"The program did not report a whole run:\n{output}")
    return done
