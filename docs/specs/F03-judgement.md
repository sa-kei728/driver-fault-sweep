# F03: Judge the Driver

[日本語](../ja/specs/F03-judgement.md)

## Why

After a failed transfer, a driver has to say so, work again, and not take forever. This feature looks at each pair of [the sweep](F02-sweep.md) and says for each of the three whether it holds, and why. It also judges readings without a fault. To show that the judgement finds something, it comes with drivers that are broken on purpose (F07).

It fulfils REQ-014 to REQ-025, REQ-037 to REQ-039, REQ-050, and REQ-051 in `docs/requirements.md`.

## Behavior

After the operation with the failed transfer, no transfer fails any more. An operation that puts the settings of the device back, such as a resume, is done again if it returned an error. Then the device gets another temperature, and the driver reads it.

| Item | Passes when |
|---|---|
| `ERROR_RETURN` | The operation returned a negative number. It does not have to be -EIO |
| `RECOVERY` | The reading at the end returned no error and the new temperature. For an operation that puts the settings back, they also have to be the same as in the run without a fault, before that reading, and the operation must not return a negative number when it is done again |
| `TIME` | The operation took at most 100 ms longer than without a fault, in the time of the simulation, and the program was not killed |

- When the operation returned no error, the judgement also says whether the value was right at that time. It tells a driver that tried again from one that hid the error. `ERROR_RETURN` fails for both.
- A failure that is on purpose, such as that of a driver that tries again, can be put on [a list of exemptions](../interfaces/command.md#exemptions) with a reason. It becomes `EXEMPT`, and does not count. The other items of the pair stay as they are.
- An exemption without a reason, or one that does not fit to the transfers of the run without a fault, stops the tool. Otherwise it could hide another problem after the driver has changed.
- An old temperature right after the failure is no reason to fail.
- An operation that is done again has no fault, so a driver that has recovered returns no error there. One that does fails `RECOVERY`, also when the settings and the temperature are right.
- After a program was killed or crashed, what it did not come to has failed, and the reason says how the program ended. If it crashed within the operation, `TIME` is `NOT_JUDGED`, because nobody knows how long the operation would have taken.
- A pair with the outcome `NOT_FAILED` has no judgement. Neither does a scenario that was not swept.

## Normal Checks

A driver can also be wrong when nothing fails, such as below 0 degrees. A normal check gives the device a few values, one in each run, and reads each with the driver. No transfer fails. The values are the ends of the range, 0, and one with a fraction on each side of 0.

- The check passes when the reading returned 0 and the value differs from the given one by at most one step of the device. The emulator may round the value, so one step says nothing about the driver.
- A driver that returns an error and still gives the right value fails. Without a fault, there is nothing to report.
- After a program was killed or crashed within the reading, the check has failed, and the reason says how the program ended.
- When the emulator does not take the value, the pair has the outcome `NOT_SET` and no judgement. This says nothing about the driver.
- The normal checks and the sweep do not depend on each other. When a scenario is not ready, the normal checks still run, and show what is wrong without a fault.
- The list of exemptions is only for failed transfers.

## Parts

| Part | Knows about the device |
|---|---|
| `driver_fault_sweep/judgement.py`: the three items, the normal checks, and their reasons. It does not know the bus either | No |
| `driver_fault_sweep/normal.py`: goes through the values of the normal checks, and says how each run ended | No |
| `driver_fault_sweep/exemptions.py`: reads the list, compares it with the transfers, and exempts | No |
| `app/src/main.c`: measures the operation, does it again, and reports | No |
| `app/src/temperature.c`: the reading at the end, and the temperature that it expects, for all temperature sensors | Only that it is a temperature sensor |
| `app/src/p3t1755.c`, `app/src/adt7420.c`: which scenarios put the settings back, and the values and the step of the normal check | Yes |

## Broken Drivers

Each is a patch in `tests/native_sim/broken_drivers/`, and its first line says what it does. All are for the P3T1755. With the unmodified drivers of the P3T1755 and the ADT7420, each of the 10 pairs of the sweep and of the 10 pairs of the normal checks passes everything.

| Patch | What fails |
|---|---|
| `ignores_read_error` | `ERROR_RETURN`, and the value is wrong |
| `retries` | `ERROR_RETURN`, and the value is right |
| `stays_broken`, `keeps_old_value` | `RECOVERY` |
| `keeps_resume_error` | `RECOVERY`, although the settings are right |
| `ignores_resume_error` | `ERROR_RETURN`, and `RECOVERY` because of the settings |
| `waits` | `TIME` |
| `stops` | All three |
| `crashes`, `panics` | `ERROR_RETURN` and `RECOVERY`. `TIME` is not judged |
| `refuses_negative`, `drops_sign` | Only the normal check, at the two values below 0 |

## Acceptance

F03-1 to F03-14, F03-21 to F03-23, and F07-1 to F07-3 in `docs/requirements.md`. Their tests are in `tests/native_sim/test_broken_drivers.py` and `tests/test_judgement.py`, those of the runs of normal checks in `tests/test_normal.py`, those of the exemptions in `tests/native_sim/test_command.py` and `tests/test_exemptions.py`, and [the development environment](../development.md) says how to run them.
