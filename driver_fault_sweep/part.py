"""Reads the definition of a part, and makes the table for its emulator from it.

docs/interfaces/part-definition.md describes the format. The build of the program runs this file as a script with the
Python of Zephyr, so it needs nothing else of this package.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

# app/src/part_emul.h has room for so many.
MAX_REGISTERS = 16
MICRO = 1_000_000
NAME = re.compile(r"[a-z][a-z0-9_]*")
COMPATIBLE = re.compile(r"[a-z0-9]+,[a-z0-9][a-z0-9-]*")
# Each value says where the data sheet has it.
ORIGIN = "from"
READ_ONLY, WRITABLE = ACCESSES = ("ro", "rw")
CONTINUOUS, ONE_SHOT = BEHAVIORS = ("continuous", "one_shot")

Entry = Mapping[str, Any]


class DefinitionError(Exception):
    """The definition has mistakes. No table comes from it."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Kind:
    """What an item of the definition may be."""

    words: str
    fits: Callable[[Any], bool]
    required: bool = True


def whole(low: int, high: int) -> Callable[[Any], bool]:
    """A whole number. To Python, true is one too, but not to the reader of a definition."""
    return lambda value: isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def is_text(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def is_name(value: Any) -> bool:
    return isinstance(value, str) and NAME.fullmatch(value) is not None


def is_compatible(value: Any) -> bool:
    return isinstance(value, str) and COMPATIBLE.fullmatch(value) is not None


def is_step(value: Any) -> bool:
    """A step that is a whole number of millionths, as the program counts."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    step = Decimal(str(value))
    return step.is_finite() and step > 0 and step * MICRO % 1 == 0


def is_condition(value: Any) -> bool:
    """One bit and its value, such as {sd: 1}."""
    if not isinstance(value, dict) or len(value) != 1:
        return False
    ((field, bit),) = value.items()
    return is_name(field) and whole(0, 1)(bit)


TEXT = Kind("a text", is_text)
REFERENCE = Kind("a name", is_name)
CONDITION = Kind("one bit and its value, 0 or 1", is_condition)
FROM = Kind("the place in the data sheet", is_text)
TOP = ("registers", "fields", "channels", "behavior")
PART: Mapping[str, Kind] = {
    "part": Kind("the compatible of the devicetree", is_compatible),
    "source": Kind("the data sheet with its revision", is_text),
    **{name: Kind("a list of names with their items", lambda value: isinstance(value, dict)) for name in TOP},
}
REGISTER: Mapping[str, Kind] = {
    "addr": Kind("a number from 0x00 to 0xFF", whole(0, 0xFF)),
    "bytes": Kind("1 or 2", whole(1, 2)),
    "access": Kind(" or ".join(ACCESSES), lambda value: value in ACCESSES),
    "reset": Kind("a number from 0x0000 to 0xFFFF", whole(0, 0xFFFF)),
    ORIGIN: FROM,
}
FIELD: Mapping[str, Kind] = {
    "reg": REFERENCE,
    "bit": Kind("a number from 0 to 15", whole(0, 15)),
    "bits": Kind("a number from 1 to 16", whole(1, 16), required=False),
    "reads": Kind("0", whole(0, 0), required=False),
    ORIGIN: FROM,
}
CHANNEL: Mapping[str, Kind] = {
    "reg": REFERENCE,
    "pos": Kind("a number from 0 to 15", whole(0, 15)),
    "bits": Kind("a number from 1 to 16", whole(1, 16)),
    "signed": Kind("true or false", lambda value: isinstance(value, bool)),
    "lsb": Kind("a number above 0 with at most 6 decimal places", is_step),
    ORIGIN: FROM,
}
BEHAVIOR: Mapping[str, Mapping[str, Kind]] = {
    CONTINUOUS: {"when": CONDITION, "update": REFERENCE, ORIGIN: FROM},
    ONE_SHOT: {
        "when": CONDITION,
        "start": CONDITION,
        "after_us": Kind("a number from 1 to 1000000", whole(1, MICRO)),
        "update": REFERENCE,
        ORIGIN: FROM,
    },
}


def check_items(place: str, entry: Any, kinds: Mapping[str, Kind]) -> Iterator[str]:
    """The items that are missing, unknown, or have a value that does not fit."""
    if not isinstance(entry, dict):
        yield f"{place}: has to be a list of items"
        return
    start = f"{place}." if place else ""
    for name in entry:
        if name not in kinds:
            yield f"{start}{name}: unknown item"
    for name, kind in kinds.items():
        if name not in entry:
            if kind.required:
                yield f"{start}{name}: missing. It has to be {kind.words}"
        elif not kind.fits(entry[name]):
            yield f"{start}{name}: {entry[name]!r} is not {kind.words}"


def check_group(place: str, group: Entry, kinds: Mapping[str, Kind]) -> Iterator[str]:
    """The entries of a group whose names are free, such as the registers."""
    if not group:
        yield f"{place}: empty"
    for name, entry in group.items():
        if not is_name(name):
            yield f"{place}.{name}: a name has only small letters, digits, and _"
        yield from check_items(f"{place}.{name}", entry, kinds)


def check_behavior(behavior: Entry) -> Iterator[str]:
    for name in behavior:
        if name not in BEHAVIOR:
            yield f"behavior.{name}: unknown item"
    for name, kinds in BEHAVIOR.items():
        if name in behavior:
            yield from check_items(f"behavior.{name}", behavior[name], kinds)
        else:
            yield f"behavior.{name}: missing"


def check_structure(definition: Any) -> Iterator[str]:
    """Everything that one item shows by itself."""
    problems = list(check_items("", definition, PART))
    yield from problems
    if problems:
        return
    yield from check_group("registers", definition["registers"], REGISTER)
    yield from check_group("fields", definition["fields"], FIELD)
    yield from check_group("channels", definition["channels"], CHANNEL)
    yield from check_behavior(definition["behavior"])
    if len(definition["registers"]) > MAX_REGISTERS:
        yield f"registers: {len(definition['registers'])} registers, but the emulator has room for {MAX_REGISTERS}"


def check_registers(registers: Entry) -> Iterator[str]:
    names: dict[int, str] = {}
    for name, register in registers.items():
        if register["reset"] >= 1 << 8 * register["bytes"]:
            yield f"registers.{name}.reset: more than {register['bytes']} byte"
        first = names.setdefault(register["addr"], name)
        if first != name:
            yield f"registers.{name}.addr: the same as the one of {first}"


def width(field: Entry) -> int:
    """How many bits a field has."""
    bits: int = field.get("bits", 1)
    return bits


def check_places(group: str, entries: Entry, registers: Entry) -> Iterator[str]:
    """That each field and each channel is in a register."""
    for name, entry in entries.items():
        place = f"{group}.{name}"
        if entry["reg"] not in registers:
            yield f"{place}.reg: there is no register {entry['reg']}"
            continue
        end = entry["bit"] + width(entry) if "bit" in entry else entry["pos"] + entry["bits"]
        if end > 8 * registers[entry["reg"]]["bytes"]:
            yield f"{place}: past the end of the register {entry['reg']}"


def conditions(definition: Entry) -> dict[str, Entry]:
    """Each condition with its place."""
    behavior = definition["behavior"]
    return {
        f"behavior.{CONTINUOUS}.when": behavior[CONTINUOUS]["when"],
        f"behavior.{ONE_SHOT}.when": behavior[ONE_SHOT]["when"],
        f"behavior.{ONE_SHOT}.start": behavior[ONE_SHOT]["start"],
    }


def check_modes(definition: Entry) -> Iterator[str]:
    """That the behavior names fields of one register, and one channel."""
    fields = definition["fields"]
    used = set()
    for place, condition in conditions(definition).items():
        (field,) = condition
        if field not in fields:
            yield f"{place}: there is no field {field}"
            continue
        used.add(fields[field]["reg"])
        if width(fields[field]) > 1:
            yield f"{place}: {field} has more than one bit"
    if len(used) > 1:
        yield f"behavior: the conditions are in more than one register: {', '.join(sorted(used))}"
    updated = {name: definition["behavior"][name]["update"] for name in BEHAVIORS}
    for name, channel in updated.items():
        if channel not in definition["channels"]:
            yield f"behavior.{name}.update: there is no channel {channel}"
    if len(set(updated.values())) > 1:
        yield "behavior: both have to update the same channel"


def check(definition: Any) -> None:
    """Raises an error with all mistakes. References count only when each item is right by itself."""
    problems = list(check_structure(definition))
    if not problems:
        registers = definition["registers"]
        problems += check_registers(registers)
        problems += check_places("fields", definition["fields"], registers)
        problems += check_places("channels", definition["channels"], registers)
        problems += check_modes(definition)
    if problems:
        raise DefinitionError(problems)


def repeated(node: Any, place: str = "") -> Iterator[str]:
    """The names that a mapping has twice. YAML would silently take the last one."""
    seen = set()
    for key, value in node.value if node.id == "mapping" else ():
        name = f"{place}{key.value}"
        if name in seen:
            yield f"{name}: more than once"
        seen.add(name)
        yield from repeated(value, f"{name}.")


def load(text: str) -> Any:
    """The content of a definition. The tests of the documents run without PyYAML, so only this needs it."""
    import yaml

    try:
        node = yaml.compose(text, Loader=yaml.SafeLoader)
        content = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise DefinitionError([f"not YAML: {error}"]) from error
    problems = [] if node is None else list(repeated(node))
    if problems:
        raise DefinitionError(problems)
    return content


def mask(entry: Entry) -> int:
    """The bits of a field."""
    bit: int = entry["bit"]
    return ((1 << width(entry)) - 1) << bit


def register_row(name: str, definition: Entry) -> str:
    register = definition["registers"][name]
    zero = sum(mask(field) for field in definition["fields"].values() if field["reg"] == name and "reads" in field)
    writable = "true" if register["access"] == WRITABLE else "false"
    return (
        f"\t/* {name} */\n\t{{.address = 0x{register['addr']:02x}, .bytes = {register['bytes']}, "
        f".writable = {writable}, .reset = 0x{register['reset']:04x}, .reads_zero = 0x{zero:04x}}},"
    )


def condition_value(definition: Entry, condition: Entry) -> str:
    ((field, value),) = condition.items()
    bit = mask(definition["fields"][field])
    return f"{{.mask = 0x{bit:04x}, .value = 0x{bit * value:04x}}}"


def table(definition: Entry, origin: str) -> str:
    """The definition in C, for the emulator."""
    registers = list(definition["registers"])
    one_shot = definition["behavior"][ONE_SHOT]
    channel = definition["channels"][one_shot["update"]]
    (start,) = one_shot["start"]
    continuous, single, begin = (condition_value(definition, each) for each in conditions(definition).values())
    rows = "\n".join(register_row(name, definition) for name in registers)
    return f"""/* Made from {origin}. Change it there. */

#define DT_DRV_COMPAT {re.sub("[,-]", "_", definition["part"])}

#include "part_emul.h"

static const struct part_register registers[] = {{
{rows}
}};

static const struct part_definition definition = {{
	.registers = registers,
	.register_count = ARRAY_SIZE(registers),
	.value_register = {registers.index(channel["reg"])},
	.value_position = {channel["pos"]},
	.value_bits = {channel["bits"]},
	.mode_register = {registers.index(definition["fields"][start]["reg"])},
	.continuous = {continuous},
	.one_shot = {single},
	.start = {begin},
	.conversion_us = {one_shot["after_us"]},
}};

PART_EMUL_DEFINE(definition)
"""


def constants(definition: Entry, origin: str) -> str:
    """The step and the range of each channel in C, for the scenarios."""
    part = definition["part"].partition(",")[2].replace("-", "_")
    lines = [f"/* Made from {origin}. Change it there. */", "", "#pragma once", ""]
    for name, channel in definition["channels"].items():
        prefix = f"{part}_{name}".upper()
        values = 1 << channel["bits"]
        low = -values // 2 if channel["signed"] else 0
        lines += [
            f"#define {prefix}_STEP_MICRO {int(Decimal(str(channel['lsb'])) * MICRO)}",
            f"#define {prefix}_MIN ({low})",
            f"#define {prefix}_MAX {low + values - 1}",
        ]
    return "\n".join(lines) + "\n"


def make(source: Path, folder: Path) -> None:
    """Writes the files, or nothing if the definition has a mistake."""
    definition = load(source.read_text(encoding="utf-8"))
    check(definition)
    files = {
        f"{source.stem}_part.c": table(definition, source.name),
        f"{source.stem}_part.h": constants(definition, source.name),
    }
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")


def main(arguments: list[str]) -> int:
    if len(arguments) != 2:
        print("usage: part.py <definition> <folder>", file=sys.stderr)
        return 2
    source, folder = map(Path, arguments)
    try:
        make(source, folder)
    except DefinitionError as error:
        for problem in error.problems:
            print(f"{source.name}: {problem}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
