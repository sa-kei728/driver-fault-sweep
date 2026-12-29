"""Shows what came out of a sweep: as a table, as JSON, and as an exit code.

docs/interfaces/command.md describes all three. Nothing here judges the driver.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any

from driver_fault_sweep.devices import Device
from driver_fault_sweep.exemptions import Exemption
from driver_fault_sweep.judgement import Item, Judged, Judgement, Verdict
from driver_fault_sweep.program import Listing, describe
from driver_fault_sweep.sweep import Result, Status

EXIT_PASSED = 0
EXIT_FAILED = 1
EXIT_NOT_TESTED = 2

HEAD = ("Scenario", "k", "Failed transfer", "Returned", "Error return", "Recovery", "Time", "Reason")
DEVICE_HEAD = ("Device", "Address", "Scenarios")
NOTHING = "-"
NOT_SUPPORTED = "not supported"


class Overall(Enum):
    """All judgements of one pair in one word."""

    PASSED = "passed"
    FAILED = "failed"
    # The transfer never came, so the pair says nothing about the driver.
    TEST_ERROR = "test error"


@dataclass(frozen=True)
class Report:
    """The scenarios that were tried, with the judgements of their pairs, and all devices, tried or not."""

    listing: Listing
    devices: tuple[Device, ...]
    results: tuple[Result, ...]
    judged: tuple[Judged, ...]
    exemptions: tuple[Exemption, ...] = ()

    def pairs(self, scenario: str) -> tuple[Judged, ...]:
        return tuple(judged for judged in self.judged if judged.pair.scenario == scenario)

    def scenarios_of(self, device: Device) -> list[str]:
        """All scenarios that there are, also when only one of them was tried."""
        return [scenario.name for scenario in self.listing.scenarios if scenario.device == device.name]

    def devices_tried(self) -> dict[str, str]:
        """The device of each scenario that was tried."""
        tried = {result.scenario for result in self.results}
        return {scenario.name: scenario.device for scenario in self.listing.scenarios if scenario.name in tried}

    def exemptions_used(self) -> dict[Exemption, bool]:
        """Whether each exemption had a failure to exempt. Those of pairs that were not tried are left out."""
        tried = {(judged.pair.scenario, judged.pair.number): judged.judgements for judged in self.judged}
        used = {}
        for exemption in self.exemptions:
            judgements = tried.get((exemption.scenario, exemption.number))
            if judgements is not None:
                found = judgements.get(exemption.item)
                used[exemption] = found is not None and found.verdict is Verdict.EXEMPT
        return used


def overall(judged: Judged) -> Overall:
    if not judged.judgements:
        return Overall.TEST_ERROR
    verdicts = {judgement.verdict for judgement in judged.judgements.values()}
    return Overall.PASSED if verdicts <= {Verdict.PASSED, Verdict.EXEMPT} else Overall.FAILED


def exit_code(report: Report) -> int:
    """What could not be tested counts more than what failed. Nothing to fail at all is not a success either."""
    found = {overall(judged) for judged in report.judged}
    not_ready = any(result.status is Status.NOT_READY for result in report.results)
    if not_ready or not found or Overall.TEST_ERROR in found:
        return EXIT_NOT_TESTED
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
        return (*start, Overall.TEST_ERROR.value.upper(), returned, *[NOTHING] * len(Item), first_line(pair.reason))
    failed = next(transfer for transfer in pair.run.transfers if transfer.number == pair.number)
    verdicts = [shown(judged.judgements[item].verdict) for item in Item]
    return (*start, describe(failed), returned, *verdicts, why(judged))


def rows(report: Report) -> Iterator[tuple[str, ...]]:
    for result in report.results:
        if result.status is Status.SWEPT:
            yield from map(pair_row, report.pairs(result.scenario))
        else:
            status = result.status.value
            text = status.upper() if result.status is Status.NOT_READY else status
            yield (result.scenario, NOTHING, text, *[NOTHING] * (1 + len(Item)), first_line(result.reason))


def device_rows(report: Report) -> Iterator[tuple[str, ...]]:
    for device in report.devices:
        yield (device.name, f"0x{device.address:02x}", ", ".join(report.scenarios_of(device)) or NOT_SUPPORTED)


def aligned(lines: Iterable[tuple[str, ...]]) -> Iterator[str]:
    lines = list(lines)
    widths = [max(map(len, column)) for column in zip(*lines)]
    for line in lines:
        yield "  ".join(cell.ljust(width) for cell, width in zip(line, widths)).rstrip()


def exemption_lines(report: Report) -> Iterator[str]:
    """The reasons are there each time, so that somebody notices when there are more and more."""
    used = report.exemptions_used()
    for title, wanted in (("Exemptions used", True), ("Exemptions not used", False)):
        listed = [exemption for exemption, is_used in used.items() if is_used is wanted]
        if listed:
            yield from ("", f"{title}: {len(listed)}")
            yield from (f"{exemption}: {exemption.reason}" for exemption in listed)


def table(report: Report) -> str:
    listing = report.listing
    tried = ", ".join(sorted(set(report.devices_tried().values())))
    counts = Counter(overall(judged) for judged in report.judged)
    not_ready = sum(result.status is Status.NOT_READY for result in report.results)
    summary = (
        f"Pairs: {len(report.judged)}, of which {counts[Overall.PASSED]} passed, {counts[Overall.FAILED]} failed, "
        f"{counts[Overall.TEST_ERROR]} test errors. Scenarios not ready: {not_ready}"
    )
    title = f"{tried} on {listing.board}, Zephyr {listing.zephyr}"
    parts = (aligned((DEVICE_HEAD, *device_rows(report))), aligned((HEAD, *rows(report))))
    lines = (line for part in parts for line in ("", *part))
    return "\n".join((title, *lines, "", summary, *exemption_lines(report)))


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


def device_as_json(report: Report, device: Device) -> dict[str, Any]:
    return {**asdict(device), "scenarios": report.scenarios_of(device)}


def exemption_as_json(exemption: Exemption, used: bool) -> dict[str, Any]:
    return {**asdict(exemption), "item": exemption.item.name.lower(), "used": used}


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
        "exemptions": [exemption_as_json(exemption, used) for exemption, used in report.exemptions_used().items()],
    }
