"""Turns what came out of a sweep and of the normal checks into JSON, as docs/interfaces/command.md describes it."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from driver_fault_sweep.devices import Device
from driver_fault_sweep.failure_lists import Listed
from driver_fault_sweep.judgement import Judged, JudgedValue, Judgement
from driver_fault_sweep.report import KnownProblems, Report
from driver_fault_sweep.sweep import Result
from driver_fault_sweep.trials import in_all, not_passed_in, overall

# docs/interfaces/command.md says when to raise it, and what the forms before it looked like.
FORMAT = 3


def judgement_as_json(judgement: Judgement) -> dict[str, str]:
    return {"verdict": judgement.verdict.value, "reason": judgement.reason}


def pair_in_build(build: str, judged: Judged) -> dict[str, Any]:
    pair = judged.pair
    return {
        "uninitialized": build,
        "verdict": overall(judged).value,
        "judgements": {item.name.lower(): judgement_as_json(found) for item, found in judged.judgements.items()},
        "value_is_right": judged.value_is_right,
        "outcome": pair.outcome.value,
        "reason": pair.reason,
        "run": asdict(pair.run),
    }


def pair_as_json(number: int, builds: dict[str, Judged]) -> dict[str, Any]:
    return {
        "number": number,
        "verdict": in_all(builds).value,
        "failed_in": not_passed_in(builds),
        "builds": [pair_in_build(build, judged) for build, judged in builds.items()],
    }


def value_in_build(build: str, value: JudgedValue) -> dict[str, Any]:
    pair = value.pair
    return {
        "uninitialized": build,
        "verdict": overall(value).value,
        "judgement": judgement_as_json(value.judgement) if value.judgement else None,
        "outcome": pair.outcome.value,
        "reason": pair.reason,
        "run": asdict(pair.run),
    }


def value_as_json(number: int, builds: dict[str, JudgedValue]) -> dict[str, Any]:
    pair = next(iter(builds.values())).pair
    return {
        "number": number,
        "value_micro": pair.value_micro,
        "range": asdict(pair.span) if pair.span else None,
        "verdict": in_all(builds).value,
        "failed_in": not_passed_in(builds),
        "builds": [value_in_build(build, value) for build, value in builds.items()],
    }


def checks_as_json(report: Report) -> list[dict[str, Any]]:
    values = report.values()
    return [
        {
            "name": check.name,
            "device": check.device,
            "step_micro": check.step_micro,
            "pairs": [value_as_json(number, builds) for (name, number), builds in values.items() if name == check.name],
        }
        for check in report.listing.normal_checks
        if check.name in report.devices_tried()
    ]


def scenario_in_build(build: str, result: Result) -> dict[str, Any]:
    return {
        "uninitialized": build,
        "status": result.status.value,
        "reason": result.reason,
        "baseline": asdict(result.baseline) if result.baseline else None,
    }


def scenarios_as_json(report: Report) -> list[dict[str, Any]]:
    devices, pairs = report.devices_tried(), report.pairs()
    return [
        {
            "name": scenario,
            "device": devices[scenario],
            "builds": [scenario_in_build(build, result) for build, result in builds.items()],
            "pairs": [pair_as_json(number, pairs[name, number]) for name, number in sorted(pairs) if name == scenario],
        }
        for scenario, builds in report.results().items()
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
    return {
        "format": FORMAT,
        "zephyr": report.listing.zephyr,
        "board": report.listing.board,
        "builds": report.builds(),
        "devices": [device_as_json(report, device) for device in report.devices],
        "scenarios": scenarios_as_json(report),
        "normal_checks": checks_as_json(report),
        "exemptions": [listed_as_json(exemption, used=used) for exemption, used in report.exemptions_used().items()],
        "known_problems": known_as_json(report.known_problems()),
    }
