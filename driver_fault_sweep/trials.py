"""Puts what came out of the builds next to each other. They differ in how uninitialized variables are filled.

A problem that shows up in one build is a problem, because the driver is the same in all of them.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass
from enum import Enum
from typing import TypeVar, Union

from driver_fault_sweep.judgement import Judged, JudgedValue, Verdict
from driver_fault_sweep.sweep import Result

One = TypeVar("One")
Key = TypeVar("Key", bound=Hashable)
JudgedOne = Union[Judged, JudgedValue]
APair = TypeVar("APair", Judged, JudgedValue)


class Overall(Enum):
    """All judgements of one pair in one word."""

    PASSED = "passed"
    FAILED = "failed"
    # The transfer never came, or did not fail, so the pair says nothing about the driver.
    TEST_ERROR = "test error"
    # The emulator did not take the value of a normal check, so this says nothing about the driver either.
    NOT_READY = "not ready"


# What could not be tested counts more than what failed.
OVERALL_FROM_WORST = (Overall.TEST_ERROR, Overall.NOT_READY, Overall.FAILED, Overall.PASSED)
VERDICT_FROM_WORST = (Verdict.FAILED, Verdict.NOT_JUDGED, Verdict.EXEMPT, Verdict.PASSED)


@dataclass(frozen=True)
class Trial:
    """What came out of one build."""

    uninitialized: str
    results: tuple[Result, ...]
    judged: tuple[Judged, ...]
    values: tuple[JudgedValue, ...] = ()


def overall(one: JudgedOne) -> Overall:
    if isinstance(one, JudgedValue):
        if one.judgement is None:
            return Overall.NOT_READY
        return Overall.PASSED if one.judgement.verdict is Verdict.PASSED else Overall.FAILED
    if not one.judgements:
        return Overall.TEST_ERROR
    verdicts = {judgement.verdict for judgement in one.judgements.values()}
    return Overall.PASSED if verdicts <= {Verdict.PASSED, Verdict.EXEMPT} else Overall.FAILED


def in_all(builds: dict[str, APair]) -> Overall:
    """The worst of the builds, for the same pair in each."""
    return min((overall(one) for one in builds.values()), key=OVERALL_FROM_WORST.index)


def not_passed_in(builds: dict[str, APair]) -> list[str]:
    return [name for name, one in builds.items() if overall(one) is not Overall.PASSED]


def grouped(
    trials: Iterable[Trial], items: Callable[[Trial], Iterable[One]], key: Callable[[One], Key]
) -> dict[Key, dict[str, One]]:
    """The same thing in each build, by the name of the build."""
    groups: dict[Key, dict[str, One]] = {}
    for trial in trials:
        for one in items(trial):
            groups.setdefault(key(one), {})[trial.uninitialized] = one
    return groups


def merged(texts: dict[str, str]) -> str:
    """One text when the builds agree. Otherwise each with the name of its build."""
    given = {name: text for name, text in texts.items() if text}
    if len(set(given.values())) <= 1:
        return next(iter(given.values()), "")
    return ", ".join(f"{name}: {text}" for name, text in given.items())
