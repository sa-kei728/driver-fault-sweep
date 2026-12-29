"""Builds the program that runs a driver on native_sim, runs it, and reads what it reports.

docs/interfaces/program.md describes the options and the output of the program.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SOURCE = Path(__file__).resolve().parent.parent / "app"
BOARD = "native_sim/native/64"
# Everything else in the output is for people, such as a message of Zephyr.
MARK = "@ "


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
class Run:
    before: Snapshot
    transfers: tuple[Transfer, ...]
    result: int
    after: Snapshot


def checked(command: list[str], environment: Mapping[str, str] | None = None) -> str:
    done = subprocess.run(command, env=environment, check=False, capture_output=True, text=True)
    if done.returncode:
        raise ProgramError(f"{' '.join(command)}\nended with {done.returncode}\n{done.stdout}{done.stderr}")
    return done.stdout


def build(folder: Path, environment: Mapping[str, str]) -> Path:
    """Builds in the folder, and returns the program. The environment has to name Zephyr as ZEPHYR_BASE."""
    checked(["cmake", "-GNinja", "-S", str(SOURCE), "-B", str(folder), f"-DBOARD={BOARD}"], environment)
    checked(["cmake", "--build", str(folder)], environment)
    return folder / "zephyr" / "zephyr.exe"


def snapshot(event: dict[str, Any]) -> Snapshot:
    return Snapshot(event["value_micro"], event["state"])


def transfer(event: dict[str, Any]) -> Transfer:
    fields = {name: value for name, value in event.items() if name != "event"}
    if fields["first_byte"] < 0:
        fields["first_byte"] = None
    return Transfer(**fields)


def parse(output: str) -> Run:
    events = [json.loads(line[len(MARK) :]) for line in output.splitlines() if line.startswith(MARK)]
    names = [event["event"] for event in events]
    if names != ["prepared", *["transfer"] * (len(names) - 2), "operated"]:
        raise ProgramError(f"The program did not report a whole run, but {names}:\n{output}")
    before, *transfers, after = events
    return Run(snapshot(before), tuple(transfer(event) for event in transfers), after["result"], snapshot(after))


def run(program: Path, scenario: str, fail: int | None = None, *, detached: bool = False) -> Run:
    """Runs one scenario. It fails the transfer with this number, or none. Detached, it does not record either."""
    options = [f"--scenario={scenario}"]
    options += [] if fail is None else [f"--fail={fail}"]
    options += ["--detached"] if detached else []
    return parse(checked([str(program), *options]))
