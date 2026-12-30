# F03: Judge the Driver

[日本語](../ja/specs/F03-judgement.md)

## Why

After a failed transfer, a driver has to say so, work again, not take forever, and not leave a value that was never right. This feature looks at each pair of [the sweep](F02-sweep.md) and says for each of the four whether it holds, and why. It also judges the driver without a fault. To show that the judgement finds something, it comes with drivers that are broken on purpose (F07).

It fulfils REQ-014 to REQ-025, REQ-037 to REQ-039, REQ-041 to REQ-043, REQ-050 to REQ-052, REQ-070, and REQ-071 in `docs/requirements.md`.

## Behavior

After the operation with the failed transfer, no transfer fails any more. An operation that puts the settings of the device back, such as a resume, is done again if it returned an error. Then comes what an application does next: a sensor gets another temperature, and the driver reads it. The driver writes other bytes to a memory and reads them back. A check of the state of the clock MCP7940N is done once more.

| Item | Passes when |
|---|---|
| `ERROR_RETURN` | The operation returned a negative number. It does not have to be -EIO |
| `RECOVERY` | What came next returned the right number, and gave the new temperature or the bytes that were written. Without a temperature, the registers and the memory also have to be the same in the end as in the run without a fault. For an operation that puts the settings back, they have to be the same before that too, and the operation must not return a negative number when it is done again |
| `TIME` | The operation took at most 100 ms longer than without a fault, in the time of the simulation, and the program was not killed |
| `REMAINING_VALUE` | Right after the operation, the driver gives the value from before it, or the one that the run without a fault gives there. The same holds for each byte of the registers and the memory that the driver can change, and of the bytes that it read |

- When the operation returned no error, the judgement also says whether the value was right at that time. It tells a driver that tried again from one that hid the error. `ERROR_RETURN` fails for both.
- A failure that is on purpose, such as that of a driver that tries again, can be put on [a list of exemptions](../interfaces/command.md#exemptions) with a reason. It becomes `EXEMPT`, and does not count. The other items of the pair stay as they are.
- An exemption without a reason, or one that does not fit to the transfers of the run without a fault, stops the tool. Otherwise it could hide another problem after the driver has changed.
- An old temperature right after the failure is no reason to fail. It was right once. A value that is neither the old nor the new one, such as the whole degrees of one temperature with the fraction of the other, was never right, and an application cannot see that.
- To make such a mixture visible, the two temperatures of the SB-TSI, 20.75 and 30.25 degrees, differ in both of its registers.
- A temperature is compared as one value, and registers and memory byte by byte. A write of four bytes that stops after two leaves two new and two old ones, and no driver can prevent that. But a byte that was in neither place, such as a register that is written back from a variable that never received it, was made up by the driver.
- An operation that is done again has no fault, so a driver that has recovered returns no error there. One that does fails `RECOVERY`, also when the settings and the temperature are right.
- After a program was killed or crashed, what it did not come to has failed, and the reason says how the program ended. If it crashed within the operation, `TIME` is `NOT_JUDGED`, because nobody knows how long the operation would have taken. `REMAINING_VALUE` is `NOT_JUDGED` whenever the operation did not come back, because there is no value to look at.
- A pair with the outcome `NOT_FAILED` has no judgement. Neither does a scenario that was not swept.

## Normal Checks

A driver can also be wrong when nothing fails, such as below 0 degrees. A normal check gives the device a few values, one in each run, and reads each with the driver. No transfer fails. The values are the ends of the range, 0, and one with a fraction on each side of 0.

A memory has no such values. There, the driver writes a range and reads it back: the first byte, some bytes in the middle, the last byte, and all of them. Before that, each byte of the memory has another content than the driver is to write.

The P3T1755 has two checks, one while it measures all the time (NC-1), and one for a measurement on request (NC-6). On request, a conversion takes up to 12 ms, and the device gives the value from before until it ends. So the check first leaves another temperature in the device, 40 degrees Celsius, for each value that it gives. A driver that reads too early gets the 40 degrees, and fails also at 0 degrees, where a register that was never filled would look right. When it read too early, the reason has the time since the start of the conversion and the time that it needs, or says that no conversion had started.

- The check passes when the reading returned 0 and the value differs from the given one by at most one step of the device. The emulator may round the value, so one step says nothing about the driver.
- For a memory, the bytes that were read have to be the ones that were written, all of them. Nothing rounds them.
- A driver that returns an error and still gives the right value or bytes fails. Without a fault, there is nothing to report.
- After a program was killed or crashed within the reading, the check has failed, and the reason says how the program ended.
- When the emulator does not take the value, the pair has the outcome `NOT_SET` and no judgement. This says nothing about the driver.
- What the sweep finds does not change the normal checks. When a scenario is not ready, the normal checks of its device run in any case. When one of them fails, the driver is why, and [the scenario becomes `NOT_TRIED`](F02-sweep.md#behavior).
- The list of exemptions and [the list of known problems](../interfaces/command.md#known-problems) are only for failed transfers.

## Parts

| Part | Knows about the device |
|---|---|
| `driver_fault_sweep/judgement.py`: the four items, the normal checks, and their reasons. It does not know the bus either | No |
| `driver_fault_sweep/normal.py`: goes through the values and ranges of the normal checks, and says how each run ended | No |
| `driver_fault_sweep/failure_lists.py`: reads the exemptions and the known problems, compares them with the transfers, and exempts | No |
| `app/src/main.c`: reads the value before and after the operation, measures the operation, does it again, and reports | No |
| `app/src/temperature.c`: the reading at the end, and the temperature that it expects, for all temperature sensors | Only that it is a temperature sensor |
| `app/src/memory.c`: the bytes that a memory has before the operation, and that are written after it | Only that it is a memory |
| `app/src/p3t1755.c`, `app/src/adt7420.c`, `app/src/sb_tsi.c`, `app/src/mcp7940n.c`, `app/src/at24.c`: which scenarios put the settings back, what the driver can change in the device, and the values or ranges of the normal check | Yes |

## Broken Drivers

Each is a patch in `tests/native_sim/broken_drivers/`, and its first line says what it does. The last two are for the MCP7940N, and all others for the P3T1755.

With the unmodified drivers of the P3T1755, the ADT7420, the SB-TSI, the MCP7940N, and the AT24, 21 of the 28 pairs of the sweep and all 26 pairs of the normal checks pass everything. Three of the others are problems of the drivers, and not made on purpose:

- SC-8 with k=2 fails `REMAINING_VALUE`: the driver of the SB-TSI stores the whole degrees before it reads the fraction.
- SC-9 and SC-10 with k=1 fail `ERROR_RETURN`, `RECOVERY`, and `REMAINING_VALUE`: when the driver of the MCP7940N cannot read the register of the weekday, it goes on with a variable that it never set, and can write it to the register. SC-9 fails only in the build `pattern`, and SC-10 only in `zero`.

The last four, SC-13 with k=1 to 3 and SC-14 with k=1, fail only `ERROR_RETURN`, and this is on purpose: the memory does not answer while it writes a page, so the driver of the AT24 tries again for a few milliseconds, and then returns 0. `app/exemptions.json` exempts them with this reason, so they pass, and the table counts them.

| Patch | What fails |
|---|---|
| `ignores_read_error` | `ERROR_RETURN`, and the value is wrong. `REMAINING_VALUE` too, because the driver stores the 0 that it never received |
| `retries` | `ERROR_RETURN`, and the value is right |
| `stays_broken`, `keeps_old_value` | `RECOVERY` |
| `keeps_resume_error` | `RECOVERY`, although the settings are right |
| `ignores_resume_error` | `ERROR_RETURN`, and `RECOVERY` because of the settings |
| `waits` | `TIME` |
| `stops` | `ERROR_RETURN`, `RECOVERY`, and `TIME`. `REMAINING_VALUE` is not judged |
| `crashes`, `panics` | `ERROR_RETURN` and `RECOVERY`. `TIME` and `REMAINING_VALUE` are not judged |
| `refuses_negative`, `drops_sign` | Only the two normal checks, at the two values below 0 |
| `no_wait`, `wait_5ms`, `wait_8ms` | The normal check of the measurement on request, at every value. SC-2 and SC-4 are not tried |
| `no_start` | The same. The driver never starts the conversion |
| `no_wait_after_error` | `RECOVERY`, after the reading of the temperature failed. The normal checks pass |
| `skips_last_byte` | Only the normal check, at the last byte and at the whole memory |
| `stops_writing` | `RECOVERY`, after a failed write |

## Corrected Drivers

`tests/native_sim/corrected_drivers/` has a patch for each of the two drivers with a problem. With it, the driver passes all its pairs of the sweep and of the normal checks, in both builds. This shows that the judgement fails because of the problem, and not because of the device or the scenario.

| Patch | What it corrects |
|---|---|
| `sb_tsi` | The driver stores the temperature only when it has read both of its bytes |
| `mcp7940n` | The driver returns the error when it cannot read the register of the weekday, and writes nothing |

These patches are only for the tests. `sweep` always tries the drivers of Zephyr as they are.

## Acceptance

F03-1 to F03-27, and F07-1 to F07-6 in `docs/requirements.md`. Their tests are in `tests/native_sim/test_broken_drivers.py` and `tests/test_judgement.py`, those of the runs of normal checks in `tests/test_normal.py`, those of the two lists in `tests/native_sim/test_command.py` and `tests/test_failure_lists.py`, and [the development environment](../development.md) says how to run them.
