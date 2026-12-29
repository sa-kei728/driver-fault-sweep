"""Builds the programs that the tests need, each of them once."""

import functools
import os
from pathlib import Path

from driver_fault_sweep.program import build

PATCHES = Path(__file__).resolve().parent / "broken_drivers"


@functools.cache
def program(broken_driver: str = "") -> Path:
    """The program with the driver of Zephyr as it is, or with one of the patches."""
    folder = Path(os.environ["DRIVER_FAULT_SWEEP_BUILD"]) / (broken_driver or "unmodified")
    return build(folder, os.environ, PATCHES / f"{broken_driver}.patch" if broken_driver else None)
