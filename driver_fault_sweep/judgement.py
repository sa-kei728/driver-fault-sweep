"""Judges how the driver reported a failed transfer, whether it works again, how long it took, and what it left.

It also judges what the driver did when nothing failed.

docs/specs/F03-judgement.md describes the rules. Nothing here knows the bus or the device.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import Enum
from itertools import zip_longest

from driver_fault_sweep.normal import ValuePair
from driver_fault_sweep.program import (
    Content,
    Listing,
    NormalCheck,
    Reading,
    Run,
    Scenario,
    Snapshot,
    State,
    by_address,
    in_units,
)
from driver_fault_sweep.sweep import (
    Outcome,
    Pair,
    Result,
    Status,
    in_hex,
    too_early,
    wrong_effect,
    wrong_operation,
)

# How much longer than without a fault the operation may take, in milliseconds of the simulation. Real time has its own
# limit, program.TIME_LIMIT.
LONGER_MS = 100


class Item(Enum):
    """What is judged about each pair."""

    ERROR_RETURN = "error return"
    RECOVERY = "recovery"
    TIME = "time"
    REMAINING_VALUE = "remaining value"


class Verdict(Enum):
    PASSED = "passed"
    FAILED = "failed"
    # It failed, but the driver does so on purpose, and failure_lists.py has the reason.
    EXEMPT = "exempt"
    # The program ended before the operation was over, so nobody knows how long it would have taken, or what it left.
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


@dataclass(frozen=True)
class JudgedValue:
    """A value of a normal check with its judgement. There is none if the emulator did not take the value."""

    pair: ValuePair
    judgement: Judgement | None


def passed(reason: str) -> Judgement:
    return Judgement(Verdict.PASSED, reason)


def failed(reason: str) -> Judgement:
    return Judgement(Verdict.FAILED, reason)


def ending(pair: Pair | ValuePair) -> str:
    """How the program ended, without its output."""
    return pair.reason.partition("\n")[0]


def value_is_right(scenario: Scenario, run: Run) -> bool | None:
    if run.operated is None or run.operated.result < 0:
        return None
    return not wrong_operation(scenario, run.operated.after)


def error_return(scenario: Scenario, pair: Pair) -> Judgement:
    operated = pair.run.operated
    if operated is None:
        return failed(f"The operation never returned. {ending(pair)}")
    if operated.result < 0:
        return passed(f"The operation returned {operated.result}")
    value = "right" if value_is_right(scenario, pair.run) else "wrong"
    return failed(f"The operation returned {operated.result}, which is no error, and the value is {value}")


def left_state(run: Run) -> State | None:
    """What the operation left in the device. The check comes later, and may set the device itself."""
    if run.retried:
        return run.retried.state
    return run.operated.after.state if run.operated else None


def difference(state: State | None, expected: State | None) -> str:
    """The first byte that differs, or nothing."""
    actual = by_address(state or ())
    for address, byte in by_address(expected or ()).items():
        if actual.get(address) != byte:
            return f"{in_hex(actual.get(address))} at the address 0x{address:02x}, not {in_hex(byte)}"
    return ""


def wrong_check(scenario: Scenario, baseline: Run, run: Run) -> str:
    """What went wrong in the next thing that an application did, or nothing."""
    checked = run.checked
    if checked is None or baseline.checked is None:
        return "never ended"
    if checked.result != scenario.checked_result:
        expected = f", not {scenario.checked_result}" if scenario.checked_result else ""
        return f"returned {checked.result}{expected}"
    if wrong := wrong_effect(checked.after, scenario.checked_micro, scenario.checked_data):
        return wrong + too_early(checked.after.conversion)
    # A sensor shows in its value whether it works. Of a memory, the check reads only a part.
    left = difference(checked.after.state, baseline.checked.after.state) if scenario.checked_micro is None else ""
    return f"left {left}" if left else ""


def recovery(scenario: Scenario, baseline: Run, pair: Pair) -> Judgement:
    if pair.run.checked is None:
        return failed(f"The check after the operation never ended. {ending(pair)}")
    if pair.run.retried and pair.run.retried.result < 0:
        return failed(f"The operation, done again, returned {pair.run.retried.result}")
    left = difference(left_state(pair.run), left_state(baseline)) if scenario.restores_state else ""
    if left:
        return failed(f"The operation left {left}")
    if wrong := wrong_check(scenario, baseline, pair.run):
        return failed(f"The check after the operation {wrong}")
    return passed("The check after the operation was right")


def time(baseline: Run, pair: Pair) -> Judgement:
    if pair.outcome is Outcome.KILLED:
        return failed(ending(pair))
    if pair.run.operated is None or baseline.operated is None:
        return Judgement(Verdict.NOT_JUDGED, ending(pair))
    longer = pair.run.operated.duration_ms - baseline.operated.duration_ms
    judge = failed if longer > LONGER_MS else passed
    return judge(f"The operation took {longer} ms longer than without a fault")


def wrong_value(value: int | None, old: int | None, new: int | None) -> str:
    if value in (old, new) or value is None or old is None or new is None:
        return ""
    return f"the value {in_units(value)}, neither {in_units(old)} from before nor {in_units(new)} as without a fault"


def wrong_byte(place: str, found: dict[int, int], old: dict[int, int], new: dict[int, int]) -> str:
    """The first byte that is neither old nor new. Each byte counts alone, because they were written one by one."""
    for key, byte in found.items():
        if byte not in (old.get(key), new.get(key)):
            before, without = in_hex(old.get(key)), in_hex(new.get(key))
            return (
                f"{in_hex(byte)} at {place} 0x{key:02x}, neither {before} from before nor {without} as without a fault"
            )
    return ""


def by_place(data: str) -> dict[int, int]:
    return dict(enumerate(bytes.fromhex(data)))


def wrong_remains(after: Snapshot, old: Snapshot, new: Snapshot) -> str:
    """What the operation left that is neither old nor new, or nothing."""
    states = (by_address(one.state) for one in (after, old, new))
    data = (by_place(one.data) for one in (after, old, new))
    return (
        wrong_value(after.value_micro, old.value_micro, new.value_micro)
        or wrong_byte("the address", *states)
        or wrong_byte("the place", *data)
    )


def remaining_value(baseline: Run, pair: Pair) -> Judgement:
    """An application may use the value also after an error. An old value was right once, but a mixture never was."""
    before, operated = pair.run.before, pair.run.operated
    if before is None or operated is None or baseline.operated is None:
        return Judgement(Verdict.NOT_JUDGED, ending(pair))
    if wrong := wrong_remains(operated.after, before, baseline.operated.after):
        return failed(f"The operation left {wrong}")
    if operated.after.value_micro is not None:
        return passed(f"The operation left the value {in_units(operated.after.value_micro)}")
    return passed("The operation left only bytes from before, or as without a fault")


def judge_pair(scenario: Scenario, baseline: Run, pair: Pair) -> Judged:
    if pair.outcome is Outcome.NOT_FAILED:
        return Judged(pair, {})
    judgements = {
        Item.ERROR_RETURN: error_return(scenario, pair),
        Item.RECOVERY: recovery(scenario, baseline, pair),
        Item.TIME: time(baseline, pair),
        Item.REMAINING_VALUE: remaining_value(baseline, pair),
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


def first_wrong_byte(read: bytes, expected: bytes, offset: int) -> str:
    """Only the first one. A range can have so many bytes that nobody would see which one differs."""
    for place, (actual, right) in enumerate(zip_longest(read, expected), offset):
        if actual != right:
            return f"gave {in_hex(actual)} at the offset {place}, not {in_hex(right)}"
    return ""


def is_close(check: NormalCheck, value: int | None, right: int | None) -> bool:
    """The emulator may round a value, by one step."""
    return value is not None and right is not None and abs(value - right) <= check.step_micro


def wrong_reading(check: NormalCheck, read: Reading, expected: Content, offset: int) -> str:
    """How the reading differs from what is right, or nothing."""
    if read.value_micro is not None and expected.value_micro is not None:
        if is_close(check, read.value_micro, expected.value_micro):
            return ""
        old = ", the value from before" if is_close(check, read.value_micro, expected.before_micro) else ""
        wrong = f"gave {in_units(read.value_micro)}{old}, not {in_units(expected.value_micro)}"
        return wrong + too_early(read.conversion)
    return first_wrong_byte(bytes.fromhex(read.data), bytes.fromhex(expected.data), offset)


def judge_value(check: NormalCheck, pair: ValuePair) -> JudgedValue:
    """The driver has to return 0 and to give the value, or the bytes that it wrote."""
    read, expected = pair.run.read, pair.run.was_set
    if pair.outcome is Outcome.NOT_SET or expected is None:
        return JudgedValue(pair, None)
    if read is None:
        judgement = failed(f"The reading never returned. {ending(pair)}")
    elif read.result:
        judgement = failed(f"Without a fault, the driver returned {read.result}")
    elif wrong := wrong_reading(check, read, expected, pair.span.offset if pair.span else 0):
        judgement = failed(f"Without a fault, the driver {wrong}")
    else:
        judgement = passed(f"The driver was right for {pair.tried()}")
    return JudgedValue(pair, judgement)


def judge_values(checks: Iterable[NormalCheck], pairs: Iterable[ValuePair]) -> tuple[JudgedValue, ...]:
    named = {check.name: check for check in checks}
    return tuple(judge_value(named[pair.check], pair) for pair in pairs)


def not_tried(results: Iterable[Result], listing: Listing, values: Iterable[JudgedValue]) -> tuple[Result, ...]:
    """Tells a scenario that the driver kept from getting ready from one that the test did.

    The driver is the reason when it also fails a normal check of the same device in the same build.
    """
    devices = {one.name: one.device for one in listing.everything()}
    failures: dict[str, list[str]] = {}
    for value in values:
        checks = failures.setdefault(devices[value.pair.check], [])
        if value.judgement and value.judgement.verdict is Verdict.FAILED and value.pair.check not in checks:
            checks.append(value.pair.check)

    def after(result: Result) -> Result:
        checks = failures.get(devices[result.scenario])
        if result.status is not Status.NOT_READY or not checks:
            return result
        return replace(result, status=Status.NOT_TRIED, reason=f"{', '.join(checks)} failed\n{result.reason}")

    return tuple(map(after, results))
