"""Builds the programs that the tests need, each of them once."""

import functools
import os
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from driver_fault_sweep.program import Operated, Run, build

PATCHES = Path(__file__).resolve().parent / "broken_drivers"
UNMODIFIED = "unmodified"
# The driver as it is, next to a device that has no scenario.
MORE_DEVICES = "more_devices"
OVERLAY = Path(__file__).resolve().parent / f"{MORE_DEVICES}.overlay"
# Most of a build is the configuration, which uses one core.
BUILDS_AT_ONCE = 4


@functools.cache
def builds() -> dict[str, Future[Path]]:
    """Starts to build all programs: the driver of Zephyr as it is, and with each of the patches."""
    folder = Path(os.environ["DRIVER_FAULT_SWEEP_BUILD"])
    patches: dict[str, Path | None] = {UNMODIFIED: None, **{patch.stem: patch for patch in PATCHES.glob("*.patch")}}
    with ThreadPoolExecutor(BUILDS_AT_ONCE) as pool:
        started = {name: pool.submit(build, folder / name, os.environ, patch) for name, patch in patches.items()}
        more_devices = {**os.environ, "EXTRA_DTC_OVERLAY_FILE": str(OVERLAY)}
        return {**started, MORE_DEVICES: pool.submit(build, folder / MORE_DEVICES, more_devices)}


def program(broken_driver: str = UNMODIFIED) -> Path:
    return builds()[broken_driver].result()


def operated(run: Run) -> Operated:
    """The operation of a run that came so far."""
    assert run.operated is not None
    return run.operated
