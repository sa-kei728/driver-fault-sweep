"""Judges how the driver reported a failed transfer, whether it works again, and how long it took.

docs/specs/F03-judgement.md describes the rules. Nothing here knows the bus or the device.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from driver_fault_sweep.program import Run, Scenario
from driver_fault_sweep.sweep import Outcome, Pair, Result

# How much longer than without a fault the operation may take, in milliseconds of the simulation. The limit is
# provisional. Trying more devices will show whether it fits. Real time has its own limit, program.TIME_LIMIT.
LONGER_MS = 100


class Item(Enum):
    """What is judged about each pair."""

    ERROR_RETURN = "error return"
    RECOVERY = "recovery"
    TIME = "time"


class Verdict(Enum):
    PASSED = "passed"
    FAILED = "failed"
    # It failed, but the driver does so on purpose, and exemptions.py has the reason.
    EXEMPT = "exempt"
    # The program crashed before the operation was over, so nobody knows how long it would have taken.
    NOT_JUDGED = "not judged"


@dataclass(frozen=True)
class Judgement:
    verdict: Verdict
    reason: str


@dataclass(frozen=True)
class Judged:
    """A pair with its judgements. There are none if the transfer was never reached, a mistake of the test.

    The value is right or wrong only if the operation returned no error. It tells a driver that tried again from
    one that hid the error.
    """

    pair: Pair
    judgements: dict[Item, Judgement]
    value_is_right: bool | None = None


def passed(reason: str) -> Judgement:
    return Judgement(Verdict.PASSED, reason)


def failed(reason: str) -> Judgement:
    return Judgement(Verdict.FAILED, reason)


def ending(pair: Pair) -> str:
    """How the program ended, without its output."""
    return pair.reason.partition("\n")[0]


def value_is_right(scenario: Scenario, run: Run) -> bool | None:
    if run.operated is None or run.operated.result < 0:
        return None
    return run.operated.after.value_micro == scenario.expected_micro


def error_return(scenario: Scenario, pair: Pair) -> Judgement:
    operated = pair.run.operated
    if operated is None:
        return failed(f"The operation never returned. {ending(pair)}")
    if operated.result < 0:
        return passed(f"The operation returned {operated.result}")
    value = "right" if value_is_right(scenario, pair.run) else "wrong"
    return failed(f"The operation returned {operated.result}, which is no error, and the value is {value}")


def left_state(run: Run) -> int | None:
    """What the operation left in the device. The check comes later, and may set the device itself."""
    if run.retried:
        return run.retried.state
    return run.operated.after.state if run.operated else None


def recovery(scenario: Scenario, baseline: Run, pair: Pair) -> Judgement:
    checked = pair.run.checked
    if checked is None:
        return failed(f"There was no reading after the operation. {ending(pair)}")
    if pair.run.retried and pair.run.retried.result < 0:
        return failed(f"The operation, done again, returned {pair.run.retried.result}")
    if checked.result:
        return failed(f"The reading after the operation returned {checked.result}")
    if checked.value_micro != scenario.checked_micro:
        return failed(f"The reading after the operation gave {checked.value_micro}, not {scenario.checked_micro}")
    left, expected = left_state(pair.run), left_state(baseline)
    if scenario.restores_state and left != expected:
        return failed(f"The operation left the state {left}, not {expected}")
    return passed("The reading after the operation was right")


def time(baseline: Run, pair: Pair) -> Judgement:
    if pair.outcome is Outcome.KILLED:
        return failed(ending(pair))
    if pair.run.operated is None or baseline.operated is None:
        return Judgement(Verdict.NOT_JUDGED, ending(pair))
    longer = pair.run.operated.duration_ms - baseline.operated.duration_ms
    judge = failed if longer > LONGER_MS else passed
    return judge(f"The operation took {longer} ms longer than without a fault")


def judge_pair(scenario: Scenario, baseline: Run, pair: Pair) -> Judged:
    if pair.outcome is Outcome.NOT_FAILED:
        return Judged(pair, {})
    judgements = {
        Item.ERROR_RETURN: error_return(scenario, pair),
        Item.RECOVERY: recovery(scenario, baseline, pair),
        Item.TIME: time(baseline, pair),
    }
    return Judged(pair, judgements, value_is_right(scenario, pair.run))


def judge(scenarios: Iterable[Scenario], results: Iterable[Result]) -> tuple[Judged, ...]:
    """Judges each pair of a sweep. A scenario that was not swept has none."""
    named = {scenario.name: scenario for scenario in scenarios}
    return tuple(
        judge_pair(named[result.scenario], result.baseline, pair)
        for result in results
        if result.baseline
        for pair in result.pairs
    )
