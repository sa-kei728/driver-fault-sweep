# F03: Judge the Driver

[日本語](../ja/specs/F03-judgement.md)

## Why

After a failed transfer, a driver has to say so, work again, and not take forever. This feature looks at each pair of [the sweep](F02-sweep.md) and says for each of the three whether it holds, and why. To show that the judgement finds something, it comes with drivers that are broken on purpose (F07).

It fulfils REQ-014 to REQ-025, and REQ-037 to REQ-039 in `docs/requirements.md`.

## Behavior

After the operation with the failed transfer, no transfer fails any more. An operation that puts the settings of the device back, such as a resume, is done again if it returned an error. Then the device gets another temperature, and the driver reads it.

| Item | Passes when |
|---|---|
| `ERROR_RETURN` | The operation returned a negative number. It does not have to be -EIO |
| `RECOVERY` | The reading at the end returned no error and the new temperature. For an operation that puts the settings back, they also have to be the same as in the run without a fault, before that reading, and the operation must not return a negative number when it is done again |
| `TIME` | The operation took at most 100 ms longer than without a fault, in the time of the simulation, and the program was not killed. The limit is provisional |

- When the operation returned no error, the judgement also says whether the value was right at that time. It tells a driver that tried again from one that hid the error. `ERROR_RETURN` fails for both.
- A failure that is on purpose, such as that of a driver that tries again, can be put on [a list of exemptions](../interfaces/command.md#exemptions) with a reason. It becomes `EXEMPT`, and does not count. The other items of the pair stay as they are.
- An exemption without a reason, or one that does not fit to the transfers of the run without a fault, stops the tool. Otherwise it could hide another problem after the driver has changed.
- An old temperature right after the failure is no reason to fail.
- An operation that is done again has no fault, so a driver that has recovered returns no error there. One that does fails `RECOVERY`, also when the settings and the temperature are right.
- After a program was killed or crashed, what it did not come to has failed, and the reason says how the program ended. If it crashed within the operation, `TIME` is `NOT_JUDGED`, because nobody knows how long the operation would have taken.
- A pair with the outcome `NOT_FAILED` has no judgement. Neither does a scenario that was not swept.

## Parts

| Part | Knows about the device |
|---|---|
| `driver_fault_sweep/judgement.py`: the three items and their reasons. It does not know the bus either | No |
| `driver_fault_sweep/exemptions.py`: reads the list, compares it with the transfers, and exempts | No |
| `app/src/main.c`: measures the operation, does it again, and reports | No |
| `app/src/p3t1755.c`: the reading at the end, the temperature that it expects, and which scenarios put the settings back | Yes |

## Broken Drivers

Each is a patch in `tests/native_sim/broken_drivers/`, and its first line says what it does. With the unmodified driver, each of the 5 pairs passes everything.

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

## Acceptance

F03-1 to F03-14, and F07-1 to F07-3 in `docs/requirements.md`. Their tests are in `tests/native_sim/test_broken_drivers.py` and `tests/test_judgement.py`, those of the exemptions in `tests/native_sim/test_command.py` and `tests/test_exemptions.py`, and [the development environment](../development.md) says how to run them.
