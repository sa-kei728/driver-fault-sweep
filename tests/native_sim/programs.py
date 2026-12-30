"""Builds the programs that the tests need, each of them once.

Uninitialized variables are 0 in all of them, except in one with the drivers of Zephyr as they are.
"""

from __future__ import annotations

import functools
import os
from collections.abc import Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from driver_fault_sweep.program import FILLS, Operated, Run, build

PATCHES = Path(__file__).resolve().parent / "broken_drivers"
ZERO, PATTERN = FILLS
UNMODIFIED = "unmodified"
UNMODIFIED_PATTERN = "unmodified_pattern"
# The drivers as they are, next to a device that has no scenario.
MORE_DEVICES = "more_devices"
OVERLAY = Path(__file__).resolve().parent / f"{MORE_DEVICES}.overlay"
# Most of a build is the configuration, which uses one core.
BUILDS_AT_ONCE = 4


@functools.cache
def builds() -> dict[str, Future[Path]]:
    """Starts to build all programs: the drivers of Zephyr as they are, and with each of the patches."""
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
            **{patch.stem: start(patch.stem, patch=patch) for patch in PATCHES.glob("*.patch")},
        }


def program(broken_driver: str = UNMODIFIED) -> Path:
    return builds()[broken_driver].result()


def operated(run: Run) -> Operated:
    """The operation of a run that came so far."""
    assert run.operated is not None
    return run.operated
