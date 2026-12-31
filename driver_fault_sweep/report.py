"""Shows what came out of a sweep and of the normal checks: as a table, and as an exit code.

docs/interfaces/command.md describes both. The JSON is in record.py. Nothing here judges the driver.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from driver_fault_sweep.devices import Device
from driver_fault_sweep.failure_lists import Listed
from driver_fault_sweep.judgement import Item, Judged, JudgedValue, Verdict
from driver_fault_sweep.program import Listing, describe
from driver_fault_sweep.sweep import Result, Status
from driver_fault_sweep.trials import (
    VERDICT_FROM_WORST,
    Overall,
    Trial,
    grouped,
    in_all,
    merged,
    not_passed_in,
    overall,
)

EXIT_PASSED = 0
EXIT_FAILED = 1
EXIT_NOT_TESTED = 2

ITEM_HEAD = tuple(item.value.capitalize() for item in Item)
HEAD = ("Scenario", "k", "Failed transfer", "Returned", *ITEM_HEAD, "Normal", "Failed in", "Reason")
DEVICE_HEAD = ("Device", "Address", "Scenarios", "Normal checks")
PART_HEAD = ("Part", "Failed transfers", "Normal checks")
NOTHING = "-"
NOT_SUPPORTED = "not supported"


@dataclass(frozen=True)
class KnownProblems:
    """The list of the known problems next to what failed. Those of pairs that were not tried are left out."""

    found: tuple[Listed, ...]
    not_found: tuple[Listed, ...]
    new: tuple[str, ...]


@dataclass(frozen=True)
class Report:
    """What was tried in each build, with the judgements of all pairs, and all devices, tried or not."""

    # The builds have the same one, except for how they fill uninitialized variables.
    listing: Listing
    devices: tuple[Device, ...]
    trials: tuple[Trial, ...]
    exemptions: tuple[Listed, ...] = ()
    # Without a list, each failure counts.
    known: tuple[Listed, ...] | None = None

    def builds(self) -> list[str]:
        return [trial.uninitialized for trial in self.trials]

    def results(self) -> dict[str, dict[str, Result]]:
        """Each scenario in each build."""
        return grouped(self.trials, lambda trial: trial.results, lambda result: result.scenario)

    def pairs(self) -> dict[tuple[str, int], dict[str, Judged]]:
        """Each failed transfer in each build."""
        return grouped(self.trials, lambda trial: trial.judged, lambda one: (one.pair.scenario, one.pair.number))

    def values(self) -> dict[tuple[str, int], dict[str, JudgedValue]]:
        """Each pair of the normal checks in each build."""
        return grouped(self.trials, lambda trial: trial.values, lambda one: (one.pair.check, one.pair.number))

    def scenarios_of(self, device: Device) -> list[str]:
        """All scenarios that there are, also when only one of them was tried."""
        return [scenario.name for scenario in self.listing.scenarios if scenario.device == device.name]

    def checks_of(self, device: Device) -> list[str]:
        return [check.name for check in self.listing.normal_checks if check.device == device.name]

    def devices_tried(self) -> dict[str, str]:
        """The device of each scenario and each normal check that was tried."""
        tried = {*self.results(), *(check for check, _ in self.values())}
        return {one.name: one.device for one in self.listing.everything() if one.name in tried}

    def with_verdict(self, verdict: Verdict) -> dict[tuple[str, int, Item], dict[str, str]]:
        """The judgements with this verdict, with the reason in each build that has it."""
        found: dict[tuple[str, int, Item], dict[str, str]] = {}
        for pair, builds in self.pairs().items():
            for build, judged in builds.items():
                for item, judgement in judged.judgements.items():
                    if judgement.verdict is verdict:
                        found.setdefault((*pair, item), {})[build] = judgement.reason
        return found

    def not_judged_alone(self) -> dict[tuple[str, int, Item], dict[str, str]]:
        """What was not judged in a build where nothing of the pair failed, such as after a crash that is exempt.

        The list of the known problems names only failures, so it cannot have a reason for these.
        """
        failures = self.with_verdict(Verdict.FAILED)
        explained = {(*key[:2], build) for key, reasons in failures.items() for build in reasons}
        found = {
            key: {build: reason for build, reason in reasons.items() if (*key[:2], build) not in explained}
            for key, reasons in self.with_verdict(Verdict.NOT_JUDGED).items()
        }
        return {key: reasons for key, reasons in found.items() if reasons}

    def exemptions_used(self) -> dict[Listed, bool]:
        """Whether each exemption had a failure to exempt. Those of pairs that were not tried are left out."""
        tried, exempt = self.pairs(), self.with_verdict(Verdict.EXEMPT)
        return {
            one: (one.scenario, one.number, one.item) in exempt
            for one in self.exemptions
            if (one.scenario, one.number) in tried
        }

    def known_problems(self) -> KnownProblems | None:
        if self.known is None:
            return None
        tried, failures = self.pairs(), self.with_verdict(Verdict.FAILED)
        known = {(one.scenario, one.number, one.item): one for one in self.known if (one.scenario, one.number) in tried}
        not_listed = [(key, reasons) for key, reasons in failures.items() if key not in known]
        new = [
            f"{scenario}, k={number}, {item.value}, in {', '.join(reasons)}: {merged_lines(reasons)}"
            for (scenario, number, item), reasons in (*not_listed, *self.not_judged_alone().items())
        ]
        # The list has no place for them, because an unmodified driver has to read right without a fault.
        for (check, _), builds in self.values().items():
            reasons = {name: value_reason(value) for name, value in builds.items() if overall(value) is Overall.FAILED}
            if reasons:
                tried_value = next(iter(builds.values())).pair.tried()
                new.append(f"{check}, {tried_value}, in {', '.join(reasons)}: {merged_lines(reasons)}")
        return KnownProblems(
            tuple(one for key, one in known.items() if key in failures),
            tuple(one for key, one in known.items() if key not in failures),
            tuple(new),
        )


def exit_code(report: Report) -> int:
    """What could not be tested counts more than what failed. Nothing to try at all is not a success either.

    With a list of the known problems, a difference to it counts, and not a failure. The driver is the reason when a
    scenario was not tried, so this counts as a failure, which no list can have.
    """
    found = {*map(in_all, report.pairs().values()), *map(in_all, report.values().values())}
    if scenarios_with(report, Status.NOT_READY) or not found or found & {Overall.TEST_ERROR, Overall.NOT_READY}:
        return EXIT_NOT_TESTED
    if scenarios_with(report, Status.NOT_TRIED):
        return EXIT_FAILED
    if known := report.known_problems():
        return EXIT_FAILED if known.not_found or known.new else EXIT_PASSED
    return EXIT_FAILED if Overall.FAILED in found else EXIT_PASSED


def scenarios_with(report: Report, status: Status) -> int:
    """How many scenarios have this status in some build."""
    return sum(any(result.status is status for result in builds.values()) for builds in report.results().values())


def first_line(text: str) -> str:
    """The rest is the output of the program, which is in the JSON."""
    return text.partition("\n")[0]


def merged_lines(texts: dict[str, str]) -> str:
    return merged({name: first_line(text) for name, text in texts.items()})


def shown(verdicts: Iterable[Verdict]) -> str:
    """The worst one. A failure has to catch the eye."""
    worst = min(verdicts, key=VERDICT_FROM_WORST.index, default=None)
    if worst is None:
        return NOTHING
    text: str = worst.value
    return text.upper() if worst is Verdict.FAILED else text


def why(judged: Judged) -> str:
    """The reasons of what failed. How the program ended can be a part of several, and is there once."""
    if overall(judged) is Overall.TEST_ERROR:
        return first_line(judged.pair.reason)
    reasons = [judgement.reason for judgement in judged.judgements.values() if judgement.verdict is Verdict.FAILED]
    return ". ".join(dict.fromkeys(sentence for reason in reasons for sentence in reason.split(". ")))


def value_reason(value: JudgedValue) -> str:
    if value.judgement is None:
        return first_line(value.pair.reason)
    return value.judgement.reason if value.judgement.verdict is Verdict.FAILED else ""


def failed_transfer(judged: Judged) -> str:
    pair = judged.pair
    return next((describe(transfer) for transfer in pair.run.transfers if transfer.number == pair.number), "")


def pair_row(builds: dict[str, Judged]) -> tuple[str, ...]:
    pair = next(iter(builds.values())).pair
    returned = {name: str(one.pair.run.operated.result) for name, one in builds.items() if one.pair.run.operated}
    untested = in_all(builds) is Overall.TEST_ERROR
    return (
        pair.scenario,
        str(pair.number),
        Overall.TEST_ERROR.value.upper()
        if untested
        else merged({name: failed_transfer(one) for name, one in builds.items()}),
        merged(returned) or NOTHING,
        *(shown(one.judgements[item].verdict for one in builds.values() if item in one.judgements) for item in Item),
        NOTHING,
        ", ".join(not_passed_in(builds)) or NOTHING,
        merged({name: why(one) for name, one in builds.items()}),
    )


def value_row(builds: dict[str, JudgedValue]) -> tuple[str, ...]:
    pair = next(iter(builds.values())).pair
    returned = {name: str(one.pair.run.read.result) for name, one in builds.items() if one.pair.run.read}
    untested = in_all(builds) is Overall.NOT_READY
    return (
        pair.check,
        NOTHING,
        f"none, {pair.tried()}",
        merged(returned) or NOTHING,
        *[NOTHING] * len(Item),
        Overall.NOT_READY.value.upper()
        if untested
        else shown(one.judgement.verdict for one in builds.values() if one.judgement),
        ", ".join(not_passed_in(builds)) or NOTHING,
        merged({name: value_reason(one) for name, one in builds.items()}),
    )


def status_rows(scenario: str, builds: dict[str, Result]) -> Iterator[tuple[str, ...]]:
    """Why there are no pairs of a scenario, at least in some build."""
    for status in (Status.NOT_READY, Status.NOT_TRIED, Status.NOTHING_TO_FAIL):
        reasons = {name: result.reason for name, result in builds.items() if result.status is status}
        if reasons:
            failed = status is not Status.NOTHING_TO_FAIL
            text = status.value.upper() if failed else status.value
            where = ", ".join(reasons) if failed else NOTHING
            yield (scenario, NOTHING, text, *[NOTHING] * (2 + len(Item)), where, merged_lines(reasons))


def rows(report: Report) -> Iterator[tuple[str, ...]]:
    pairs = report.pairs()
    for scenario, builds in report.results().items():
        yield from (pair_row(pairs[key]) for key in sorted(pairs) if key[0] == scenario)
        yield from status_rows(scenario, builds)
    yield from map(value_row, report.values().values())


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
        pairs = [in_all(builds) for (name, _), builds in report.pairs().items() if parts[name] == part]
        values = [in_all(builds) for (name, _), builds in report.values().items() if parts[name] == part]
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
    pairs = Counter(map(in_all, report.pairs().values()))
    values = Counter(map(in_all, report.values().values()))
    swept = (
        f"Pairs with a failed transfer: {sum(pairs.values())}, of which {pairs[Overall.PASSED]} passed, "
        f"{pairs[Overall.FAILED]} failed, {pairs[Overall.TEST_ERROR]} test errors. "
        f"Scenarios not ready: {scenarios_with(report, Status.NOT_READY)}, "
        f"not tried: {scenarios_with(report, Status.NOT_TRIED)}"
    )
    checked = (
        f"Pairs of normal checks: {sum(values.values())}, of which {values[Overall.PASSED]} passed, "
        f"{values[Overall.FAILED]} failed, {values[Overall.NOT_READY]} not ready"
    )
    return swept, checked


def table(report: Report) -> str:
    listing = report.listing
    tried = ", ".join(sorted(set(report.devices_tried().values())))
    title = (
        f"{tried} on {listing.board}, Zephyr {listing.zephyr}, uninitialized variables: {', '.join(report.builds())}"
    )
    tables = ((DEVICE_HEAD, *device_rows(report)), (HEAD, *rows(report)), (PART_HEAD, *part_rows(report)))
    lines = (line for one in tables for line in ("", *aligned(one)))
    return "\n".join((title, *lines, "", *summary(report), *list_lines(report)))
