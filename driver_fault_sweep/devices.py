"""Lists the I2C devices of a build, from its devicetree, so that nobody has to copy an address by hand.

This is the only place that knows how Zephyr stores a devicetree. A new version of Zephyr can change that.
"""

from __future__ import annotations

import importlib.util
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from driver_fault_sweep.program import Listing

CONTROLLER = "zephyr,i2c-emul-controller"
DEVICETREE = "zephyr.dts"
# Zephyr reads devicetrees with this module. It needs nothing but Python.
PARSER = "scripts/dts/python-devicetree/src/devicetree/dtlib.py"
ZEPHYR = re.compile(r"^ZEPHYR_BASE:\w+=(.+)$", re.MULTILINE)


class DeviceError(Exception):
    """The devices cannot be listed, or none of them can be tried."""


@dataclass(frozen=True)
class Device:
    """A device on an emulated I2C bus, with its name in the devicetree."""

    name: str
    address: int


def parser(build: Path) -> Any:
    """The module of the Zephyr that the program was built with, because it fits the devicetree."""
    cache = build / "CMakeCache.txt"
    zephyr = ZEPHYR.search(cache.read_text(encoding="utf-8"))
    if zephyr is None:
        raise DeviceError(f"{cache} does not name the folder of Zephyr")
    spec = importlib.util.spec_from_file_location("dtlib", Path(zephyr[1]) / PARSER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def enabled(node: Any) -> bool:
    """A node without a status is enabled."""
    status = node.props.get("status")
    return status is None or status.to_string() in ("okay", "ok")


def on_buses(tree: Any) -> Iterator[Device]:
    for node in tree.node_iter():
        compatible = node.props.get("compatible")
        if compatible is not None and CONTROLLER in compatible.to_strings() and enabled(node):
            for child in filter(enabled, node.nodes.values()):
                yield Device(child.name, child.props["reg"].to_nums()[0])


def devices(program: Path) -> tuple[Device, ...]:
    """The enabled devices on the emulated I2C buses, from the folder where the program was built."""
    path = program.parent / DEVICETREE
    try:
        # Without this, a missing file would come out as a problem of the parser.
        path.stat()
        return tuple(on_buses(parser(program.parent.parent).DT(str(path))))
    except DeviceError:
        raise
    except Exception as problem:
        # Another version of Zephyr can break this in any way, and the reason has to name the file.
        raise DeviceError(f"The devicetree {path} cannot be read: {type(problem).__name__}: {problem}") from problem


def check(found: Iterable[Device], listed: Listing) -> None:
    """Stops when the program and the devicetree do not belong together, or when there is nothing to try."""
    names = {device.name for device in found}
    missing = sorted({tried.device for tried in listed.everything()} - names)
    if missing:
        raise DeviceError(f"The program uses {', '.join(missing)}, which the devicetree does not have")
    if not listed.everything():
        there = f"none of the devices has a scenario: {', '.join(sorted(names))}" if names else "there is no I2C device"
        raise DeviceError(f"There is nothing to try, because {there}")
