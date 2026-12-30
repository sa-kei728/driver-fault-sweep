"""Shows what came out of a sweep and of the normal checks: as a table, as JSON, and as an exit code.

docs/interfaces/command.md describes all three. Nothing here judges the driver.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any

from driver_fault_sweep.devices import Device
from driver_fault_sweep.failure_lists import Listed
from driver_fault_sweep.judgement import Item, Judged, JudgedValue, Judgement, Verdict
from driver_fault_sweep.program import Listing, describe, in_units
from driver_fault_sweep.sweep import Result, Status

EXIT_PASSED = 0
EXIT_FAILED = 1
EXIT_NOT_TESTED = 2

ITEM_HEAD = tuple(item.value.capitalize() for item in Item)
HEAD = ("Scenario", "k", "Failed transfer", "Returned", *ITEM_HEAD, "Normal", "Reason")
DEVICE_HEAD = ("Device", "Address", "Scenarios", "Normal checks")
PART_HEAD = ("Part", "Failed transfers", "Normal checks")
NOTHING = "-"
NOT_SUPPORTED = "not supported"


class Overall(Enum):
    """All judgements of one pair in one word."""

    PASSED = "passed"
    FAILED = "failed"
    # The transfer never came, so the pair says nothing about the driver.
    TEST_ERROR = "test error"
    # The emulator did not take the value of a normal check, so this says nothing about the driver either.
    NOT_READY = "not ready"


@dataclass(frozen=True)
class KnownProblems:
    """The list of the known problems next to what failed. Those of pairs that were not tried are left out."""

    found: tuple[Listed, ...]
    not_found: tuple[Listed, ...]
    new: tuple[str, ...]


@dataclass(frozen=True)
class Report:
    """What was tried, with the judgements of all pairs, and all devices, tried or not."""

    listing: Listing
    devices: tuple[Device, ...]
    results: tuple[Result, ...]
    judged: tuple[Judged, ...]
    exemptions: tuple[Listed, ...] = ()
    values: tuple[JudgedValue, ...] = ()
    # Without a list, each failure counts.
    known: tuple[Listed, ...] | None = None

    def pairs(self, scenario: str) -> tuple[Judged, ...]:
        return tuple(judged for judged in self.judged if judged.pair.scenario == scenario)

    def scenarios_of(self, device: Device) -> list[str]:
        """All scenarios that there are, also when only one of them was tried."""
        return [scenario.name for scenario in self.listing.scenarios if scenario.device == device.name]

    def checks_of(self, device: Device) -> list[str]:
        return [check.name for check in self.listing.normal_checks if check.device == device.name]

    def devices_tried(self) -> dict[str, str]:
        """The device of each scenario and each normal check that was tried."""
        tried = {result.scenario for result in self.results} | {value.pair.check for value in self.values}
        return {one.name: one.device for one in self.listing.everything() if one.name in tried}

    def exemptions_used(self) -> dict[Listed, bool]:
        """Whether each exemption had a failure to exempt. Those of pairs that were not tried are left out."""
        tried = {(judged.pair.scenario, judged.pair.number): judged.judgements for judged in self.judged}
        used = {}
        for exemption in self.exemptions:
            judgements = tried.get((exemption.scenario, exemption.number))
            if judgements is not None:
                found = judgements.get(exemption.item)
                used[exemption] = found is not None and found.verdict is Verdict.EXEMPT
        return used

    def failures(self) -> dict[tuple[str, int, Item], str]:
        return {
            (judged.pair.scenario, judged.pair.number, item): judgement.reason
            for judged in self.judged
            for item, judgement in judged.judgements.items()
            if judgement.verdict is Verdict.FAILED
        }

    def known_problems(self) -> KnownProblems | None:
        if self.known is None:
            return None
        failures = self.failures()
        tried = {(judged.pair.scenario, judged.pair.number) for judged in self.judged}
        known = {(one.scenario, one.number, one.item): one for one in self.known if (one.scenario, one.number) in tried}
        new = [
            f"{scenario}, k={number}, {item.value}: {first_line(reason)}"
            for (scenario, number, item), reason in failures.items()
            if (scenario, number, item) not in known
        ]
        # The list has no place for them, because an unmodified driver has to read right without a fault.
        new += [
            f"{value.pair.check}, value {in_units(value.pair.value_micro)}: {first_line(value.judgement.reason)}"
            for value in self.values
            if value.judgement and value.judgement.verdict is Verdict.FAILED
        ]
        return KnownProblems(
            tuple(one for key, one in known.items() if key in failures),
            tuple(one for key, one in known.items() if key not in failures),
            tuple(new),
        )


def overall(judged: Judged) -> Overall:
    if not judged.judgements:
        return Overall.TEST_ERROR
    verdicts = {judgement.verdict for judgement in judged.judgements.values()}
    return Overall.PASSED if verdicts <= {Verdict.PASSED, Verdict.EXEMPT} else Overall.FAILED


def overall_value(value: JudgedValue) -> Overall:
    if value.judgement is None:
        return Overall.NOT_READY
    return Overall.PASSED if value.judgement.verdict is Verdict.PASSED else Overall.FAILED


def exit_code(report: Report) -> int:
    """What could not be tested counts more than what failed. Nothing to try at all is not a success either.

    With a list of the known problems, a difference to it counts, and not a failure.
    """
    found = {*map(overall, report.judged), *map(overall_value, report.values)}
    not_ready = any(result.status is Status.NOT_READY for result in report.results)
    if not_ready or not found or found & {Overall.TEST_ERROR, Overall.NOT_READY}:
        return EXIT_NOT_TESTED
    if known := report.known_problems():
        return EXIT_FAILED if known.not_found or known.new else EXIT_PASSED
    return EXIT_FAILED if Overall.FAILED in found else EXIT_PASSED


def first_line(text: str) -> str:
    """The rest is the output of the program, which is in the JSON."""
    return text.partition("\n")[0]


def shown(verdict: Verdict) -> str:
    """A failure has to catch the eye."""
    text: str = verdict.value
    return text.upper() if verdict is Verdict.FAILED else text


def why(judged: Judged) -> str:
    """The reasons of what failed. How the program ended can be a part of several, and is there once."""
    reasons = [judgement.reason for judgement in judged.judgements.values() if judgement.verdict is Verdict.FAILED]
    return ". ".join(dict.fromkeys(sentence for reason in reasons for sentence in reason.split(". ")))


def pair_row(judged: Judged) -> tuple[str, ...]:
    pair = judged.pair
    start = (pair.scenario, str(pair.number))
    returned = str(pair.run.operated.result) if pair.run.operated else NOTHING
    if overall(judged) is Overall.TEST_ERROR:
        return (
            *start,
            Overall.TEST_ERROR.value.upper(),
            returned,
            *[NOTHING] * (len(Item) + 1),
            first_line(pair.reason),
        )
    failed = next(transfer for transfer in pair.run.transfers if transfer.number == pair.number)
    verdicts = [shown(judged.judgements[item].verdict) for item in Item]
    return (*start, describe(failed), returned, *verdicts, NOTHING, why(judged))


def value_row(value: JudgedValue) -> tuple[str, ...]:
    pair, judgement = value.pair, value.judgement
    start = (pair.check, NOTHING, f"none, value {in_units(pair.value_micro)}")
    returned = str(pair.run.read.result) if pair.run.read else NOTHING
    verdict = shown(judgement.verdict) if judgement else Overall.NOT_READY.value.upper()
    reason = first_line(pair.reason) if judgement is None else ""
    if judgement and judgement.verdict is Verdict.FAILED:
        reason = judgement.reason
    return (*start, returned, *[NOTHING] * len(Item), verdict, reason)


def rows(report: Report) -> Iterator[tuple[str, ...]]:
    for result in report.results:
        if result.status is Status.SWEPT:
            yield from map(pair_row, report.pairs(result.scenario))
        else:
            status = result.status.value
            text = status.upper() if result.status is Status.NOT_READY else status
            yield (result.scenario, NOTHING, text, *[NOTHING] * (2 + len(Item)), first_line(result.reason))
    yield from map(value_row, report.values)


def device_rows(report: Report) -> Iterator[tuple[str, ...]]:
    for device in report.devices:
        scenarios, checks = (", ".join(names) for names in (report.scenarios_of(device), report.checks_of(device)))
        supported = NOTHING if scenarios or checks else NOT_SUPPORTED
        yield (device.name, f"0x{device.address:02x}", scenarios or supported, checks or NOTHING)


def passed_of(found: list[Overall]) -> str:
    return f"{found.count(Overall.PASSED)} of {len(found)} passed" if found else NOTHING


def part_rows(report: Report) -> Iterator[tuple[str, ...]]:
    """The same part can be there at several addresses, and counts once."""
    parts = {name: device.partition("@")[0] for name, device in report.devices_tried().items()}
    for part in dict.fromkeys(parts.values()):
        pairs = [overall(judged) for judged in report.judged if parts[judged.pair.scenario] == part]
        values = [overall_value(value) for value in report.values if parts[value.pair.check] == part]
        yield (part, passed_of(pairs), passed_of(values))


def aligned(lines: Iterable[tuple[str, ...]]) -> Iterator[str]:
    lines = list(lines)
    widths = [max(map(len, column)) for column in zip(*lines)]
    for line in lines:
        yield "  ".join(cell.ljust(width) for cell, width in zip(line, widths)).rstrip()


def with_reasons(entries: Iterable[Listed]) -> tuple[str, ...]:
    """The reasons are there each time, so that somebody notices when there are more and more."""
    return tuple(f"{entry}: {entry.reason}" for entry in entries)


def list_lines(report: Report) -> Iterator[str]:
    used = report.exemptions_used()
    parts = [
        ("Exemptions used", with_reasons(one for one, is_used in used.items() if is_used)),
        ("Exemptions not used", with_reasons(one for one, is_used in used.items() if not is_used)),
    ]
    if known := report.known_problems():
        parts += [
            ("Known problems found", with_reasons(known.found)),
            ("Known problems NOT FOUND", with_reasons(known.not_found)),
            ("NEW problems, not in the list", known.new),
        ]
    for title, lines in parts:
        if lines:
            yield from ("", f"{title}: {len(lines)}", *lines)


def summary(report: Report) -> tuple[str, str]:
    """The two are apart, because a normal check that passed says nothing about errors."""
    pairs = Counter(map(overall, report.judged))
    values = Counter(map(overall_value, report.values))
    not_ready = sum(result.status is Status.NOT_READY for result in report.results)
    swept = (
        f"Pairs with a failed transfer: {len(report.judged)}, of which {pairs[Overall.PASSED]} passed, "
        f"{pairs[Overall.FAILED]} failed, {pairs[Overall.TEST_ERROR]} test errors. Scenarios not ready: {not_ready}"
    )
    checked = (
        f"Pairs of normal checks: {len(report.values)}, of which {values[Overall.PASSED]} passed, "
        f"{values[Overall.FAILED]} failed, {values[Overall.NOT_READY]} not ready"
    )
    return swept, checked


def table(report: Report) -> str:
    listing = report.listing
    tried = ", ".join(sorted(set(report.devices_tried().values())))
    title = f"{tried} on {listing.board}, Zephyr {listing.zephyr}"
    tables = ((DEVICE_HEAD, *device_rows(report)), (HEAD, *rows(report)), (PART_HEAD, *part_rows(report)))
    lines = (line for one in tables for line in ("", *aligned(one)))
    return "\n".join((title, *lines, "", *summary(report), *list_lines(report)))


def judgement_as_json(judgement: Judgement) -> dict[str, str]:
    return {"verdict": judgement.verdict.value, "reason": judgement.reason}


def pair_as_json(judged: Judged) -> dict[str, Any]:
    pair = judged.pair
    return {
        "number": pair.number,
        "verdict": overall(judged).value,
        "judgements": {item.name.lower(): judgement_as_json(found) for item, found in judged.judgements.items()},
        "value_is_right": judged.value_is_right,
        "outcome": pair.outcome.value,
        "reason": pair.reason,
        "run": asdict(pair.run),
    }


def value_as_json(value: JudgedValue) -> dict[str, Any]:
    pair = value.pair
    return {
        "number": pair.number,
        "value_micro": pair.value_micro,
        "verdict": overall_value(value).value,
        "judgement": judgement_as_json(value.judgement) if value.judgement else None,
        "outcome": pair.outcome.value,
        "reason": pair.reason,
        "run": asdict(pair.run),
    }


def checks_as_json(report: Report) -> list[dict[str, Any]]:
    return [
        {
            "name": check.name,
            "device": check.device,
            "step_micro": check.step_micro,
            "pairs": [value_as_json(value) for value in report.values if value.pair.check == check.name],
        }
        for check in report.listing.normal_checks
        if check.name in report.devices_tried()
    ]


def device_as_json(report: Report, device: Device) -> dict[str, Any]:
    return {**asdict(device), "scenarios": report.scenarios_of(device), "normal_checks": report.checks_of(device)}


def listed_as_json(entry: Listed, **more: bool) -> dict[str, Any]:
    return {**asdict(entry), "item": entry.item.name.lower(), **more}


def known_as_json(known: KnownProblems | None) -> list[dict[str, Any]] | None:
    if known is None:
        return None
    parts = ((known.found, True), (known.not_found, False))
    return [listed_as_json(entry, found=found) for entries, found in parts for entry in entries]


def as_json(report: Report) -> dict[str, Any]:
    """Everything that the table shows, and the record of each run."""
    devices = report.devices_tried()
    scenarios = [
        {
            "name": result.scenario,
            "device": devices[result.scenario],
            "status": result.status.value,
            "reason": result.reason,
            "baseline": asdict(result.baseline) if result.baseline else None,
            "pairs": [pair_as_json(judged) for judged in report.pairs(result.scenario)],
        }
        for result in report.results
    ]
    return {
        "zephyr": report.listing.zephyr,
        "board": report.listing.board,
        "devices": [device_as_json(report, device) for device in report.devices],
        "scenarios": scenarios,
        "normal_checks": checks_as_json(report),
        "exemptions": [listed_as_json(exemption, used=used) for exemption, used in report.exemptions_used().items()],
        "known_problems": known_as_json(report.known_problems()),
    }
