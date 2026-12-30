"""Reads the lists of failures that are no surprise: what the driver does on purpose, and the problems already known.

docs/interfaces/command.md describes the files. Each entry is for one judgement of one pair, and has a reason. An
exemption keeps the failure from counting. A known problem stays a failure, and only a difference to its list is news.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from typing import Any

from driver_fault_sweep.judgement import Item, Judged, Judgement, Verdict
from driver_fault_sweep.program import Listing, describe
from driver_fault_sweep.sweep import Result, Status

FIELDS = {"scenario": str, "number": int, "transfer": str, "item": str, "reason": str}
ITEMS = {item.name.lower(): item for item in Item}


class Kind(Enum):
    """The name of the list in its file, and what one entry of it is called."""

    EXEMPTIONS = ("exemptions", "Exemption")
    KNOWN_PROBLEMS = ("known_problems", "Known problem")


class ListError(Exception):
    """The list cannot be used. The text names each entry that is wrong."""


@dataclass(frozen=True)
class Listed:
    """The transfer is there in words, so that it is noticed when the driver changes and the number means another."""

    scenario: str
    number: int
    transfer: str
    item: Item
    reason: str

    def __str__(self) -> str:
        return f"{self.scenario}, k={self.number}, {self.item.value}"


def stop_at(path: Path, problems: Iterable[str]) -> None:
    found = [f"{path}: {problem}" for problem in problems]
    if found:
        raise ListError("\n".join(found))


def problems_of_entry(entry: Any) -> Iterator[str]:
    """What is wrong with one entry, whatever the driver does."""
    if not isinstance(entry, dict) or set(entry) != set(FIELDS):
        yield f"needs the fields {', '.join(FIELDS)}, and no others"
        return
    # In Python, true is a whole number too.
    wrong = [name for name, kind in FIELDS.items() if type(entry[name]) is not kind]
    if wrong:
        yield f"has a value of the wrong type in {', '.join(wrong)}"
        return
    if entry["item"] not in ITEMS:
        yield f"has the item {entry['item']}, which is none of {', '.join(ITEMS)}"
    if not entry["reason"].strip():
        yield "has no reason"


def named(kind: Kind, place: int, entry: Any) -> str:
    """Enough to find the entry, also when some of it is missing."""
    known = [f"{name} {entry[name]}" for name in ("scenario", "number", "item") if name in entry]
    start = f"{kind.value[1]} {place}"
    return f"{start} ({', '.join(known)})" if known else start


def load(path: Path, kind: Kind) -> tuple[Listed, ...]:
    name = kind.value[0]
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as problem:
        raise ListError(f"{path} is not JSON: {problem}") from problem
    entries = content.get(name) if isinstance(content, dict) else None
    if not isinstance(entries, list) or len(content) != 1:
        raise ListError(f"{path} needs one list with the name {name}, and nothing else")
    places = enumerate(entries, start=1)
    stop_at(
        path, (f"{named(kind, place, entry)} {what}" for place, entry in places for what in problems_of_entry(entry))
    )
    found = tuple(Listed(**{**entry, "item": ITEMS[entry["item"]]}) for entry in entries)
    twice = [text for text, count in Counter(map(str, found)).items() if count > 1]
    stop_at(path, (f"{text} is there more than once" for text in twice))
    return found


def mismatch(entry: Listed, listing: Listing, results: dict[str, Result]) -> str:
    """What does not fit to the driver, or nothing. A scenario that was not tried, or not ready, cannot be compared."""
    names = [scenario.name for scenario in listing.scenarios]
    if entry.scenario not in names:
        return f"there is no such scenario, only {', '.join(names)}"
    result = results.get(entry.scenario)
    if result is None or result.baseline is None or result.status is Status.NOT_READY:
        return ""
    transfers = {transfer.number: describe(transfer) for transfer in result.baseline.transfers}
    if entry.number not in transfers:
        return f"there is no such transfer, only {len(transfers)} in all"
    actual = transfers[entry.number]
    return "" if entry.transfer == actual else f"the transfer is {actual}, not {entry.transfer}"


def check(path: Path, entries: Sequence[Listed], listing: Listing, results: Iterable[Result]) -> None:
    """Stops when an entry does not fit any more, because it could hide something else."""
    tried = {result.scenario: result for result in results}
    found = ((entry, mismatch(entry, listing, tried)) for entry in entries)
    stop_at(path, (f"{entry} does not fit: {problem}" for entry, problem in found if problem))


def exempt(exemptions: Iterable[Listed], judged: Iterable[Judged]) -> tuple[Judged, ...]:
    """Only a failure becomes exempt. The other items of the pair stay as they are."""
    listed = {(exemption.scenario, exemption.number, exemption.item) for exemption in exemptions}

    def after(pair: Judged, item: Item, judgement: Judgement) -> Judgement:
        is_listed = (pair.pair.scenario, pair.pair.number, item) in listed
        return (
            replace(judgement, verdict=Verdict.EXEMPT)
            if is_listed and judgement.verdict is Verdict.FAILED
            else judgement
        )

    return tuple(
        replace(pair, judgements={item: after(pair, item, found) for item, found in pair.judgements.items()})
        for pair in judged
    )
