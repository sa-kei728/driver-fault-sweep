"""Builds the program that runs a driver on native_sim, runs it, and reads what it reports.

docs/interfaces/program.md describes the options and the output of the program.
"""

from __future__ import annotations

import json
import signal
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

SOURCE = Path(__file__).resolve().parent.parent / "app"
BOARD = "native_sim/native/64"
# Everything else in the output is for people, such as a message of Zephyr.
MARK = "@ "
# Seconds of real time. A driver in an endless loop stops the time of the simulation, so only this ends it.
TIME_LIMIT = 5
# What the program returns for an option that is missing or wrong.
EXIT_USAGE = 2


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


@dataclass(frozen=True)
class Snapshot:
    """The value that the driver gives, in millionths, and what it has set in the device."""

    value_micro: int
    state: int


@dataclass(frozen=True)
class Scenario:
    """What the driver gives after the operation, in millionths, if nothing fails and the driver is right."""

    name: str
    expected_micro: int


@dataclass(frozen=True)
class Run:
    before: Snapshot
    transfers: tuple[Transfer, ...]
    result: int
    after: Snapshot


class Ending(Enum):
    """Why the program ended before the scenario did."""

    KILLED = "killed"
    CRASHED = "crashed"


class Unfinished(ProgramError):
    """The program ended before the scenario did. The transfers are the ones that were over by then."""

    def __init__(self, ending: Ending, reason: str, output: str) -> None:
        super().__init__(f"{reason}\n{output}".rstrip())
        self.ending = ending
        self.transfers = tuple(transfer(event) for event in events(output) if event["event"] == "transfer")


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


def transfer(event: dict[str, Any]) -> Transfer:
    fields = {name: value for name, value in event.items() if name != "event"}
    if fields["first_byte"] < 0:
        fields["first_byte"] = None
    return Transfer(**fields)


def events(output: str) -> list[dict[str, Any]]:
    """Leaves out a last line without its end, which a program leaves that is stopped while it writes."""
    lines = output.split("\n")[:-1]
    return [json.loads(line[len(MARK) :]) for line in lines if line.startswith(MARK)]


def parse(output: str) -> Run:
    found = events(output)
    names = [event["event"] for event in found]
    if names != ["prepared", *["transfer"] * (len(names) - 2), "operated"]:
        raise ProgramError(f"The program did not report a whole run, but {names}:\n{output}")
    before, *transfers, after = found
    return Run(snapshot(before), tuple(transfer(event) for event in transfers), after["result"], snapshot(after))


def crash(code: int) -> str:
    """Python gives the number of a signal as a negative code."""
    return f"The program ended with {signal.Signals(-code).name if code < 0 else f'the exit code {code}'}"


def scenarios(program: Path) -> tuple[Scenario, ...]:
    listed = events(checked([str(program), "--list"]))
    return tuple(Scenario(event["name"], event["expected_micro"]) for event in listed)


def run(program: Path, scenario: str, fail: int | None = None, *, detached: bool = False) -> Run:
    """Runs one scenario. It fails the transfer with this number, or none. Detached, it does not record either."""
    options = [f"--scenario={scenario}"]
    options += [] if fail is None else [f"--fail={fail}"]
    options += ["--detached"] if detached else []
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
    return parse(output)
