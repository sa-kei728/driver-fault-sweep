"""Builds the programs that the tests need, each of them once.

Uninitialized variables are 0 in all of them. The drivers of Zephyr as they are, and the corrected ones, have a second
program with other values in these variables.
"""

from __future__ import annotations

import functools
import os
from collections.abc import Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from driver_fault_sweep.program import FILLS, Operated, Run, build, cmake

PATCHES = Path(__file__).resolve().parent / "broken_drivers"
ZERO, PATTERN = FILLS
CORRECTIONS = PATCHES.parent / "corrected_drivers"
UNMODIFIED = "unmodified"
UNMODIFIED_PATTERN = "unmodified_pattern"
# The drivers as they are, next to a device that has no scenario.
MORE_DEVICES = "more_devices"
OVERLAY = Path(__file__).resolve().parent / f"{MORE_DEVICES}.overlay"
# The drivers as they are, with the handwritten emulator of Zephyr for the P3T1755.
HANDWRITTEN = "handwritten"
# Not a program of the tool, but tests in C of the emulator from the definition of the P3T1755.
PART_EMULATOR = "part_emulator"
# Most of a build is the configuration, which uses one core.
BUILDS_AT_ONCE = 4


def corrected(patch: Path, fill: str) -> str:
    """The name of the program with a corrected driver."""
    return f"corrected_{patch.stem}_{fill}"


@functools.cache
def builds() -> dict[str, Future[Path]]:
    """Starts to build all programs: the drivers of Zephyr as they are, broken, and corrected."""
    folder = Path(os.environ["DRIVER_FAULT_SWEEP_BUILD"])
    more_devices = {**os.environ, "EXTRA_DTC_OVERLAY_FILE": str(OVERLAY)}
    with ThreadPoolExecutor(BUILDS_AT_ONCE) as pool:

        def start(
            name: str, environment: Mapping[str, str] = os.environ, fill: str = ZERO, patch: Path | None = None
        ) -> Future[Path]:
            return pool.submit(build, folder / name, environment, fill, patch)

        return {
            UNMODIFIED: start(UNMODIFIED),
            UNMODIFIED_PATTERN: start(UNMODIFIED_PATTERN, fill=PATTERN),
            MORE_DEVICES: start(MORE_DEVICES, more_devices),
            HANDWRITTEN: pool.submit(build, folder / HANDWRITTEN, os.environ, ZERO, handwritten=True),
            PART_EMULATOR: pool.submit(
                cmake, Path(__file__).resolve().parent / PART_EMULATOR, folder / PART_EMULATOR, os.environ, []
            ),
            **{patch.stem: start(patch.stem, patch=patch) for patch in PATCHES.glob("*.patch")},
            **{
                corrected(patch, fill): start(corrected(patch, fill), fill=fill, patch=patch)
                for patch in CORRECTIONS.glob("*.patch")
                for fill in FILLS
            },
        }


def program(broken_driver: str = UNMODIFIED) -> Path:
    return builds()[broken_driver].result()


def operated(run: Run) -> Operated:
    """The operation of a run that came so far."""
    assert run.operated is not None
    return run.operated
