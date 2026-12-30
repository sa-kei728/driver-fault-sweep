# Interface: the Program on native_sim

[日本語](../ja/interfaces/program.md)

The part in C (`app/`) runs a driver and reports what happened. The part in Python (`driver_fault_sweep/program.py`) builds it, runs it, and reads the report. This document is the agreement between the two. The program does not judge anything.

One start runs one scenario, reads one value of a normal check, or lists both. A normal check gives a sensor a value and reads it with the driver, or writes a range of a memory with the driver and reads it back. No transfer fails. `docs/requirements.md` describes the scenarios and the normal checks.

## Options

| Option | Type | Default | Meaning |
|---|---|---|---|
| `--scenario=<name>` | text | none, must be given without `--list` | The scenario or the normal check to run: one of the names that `--list` gives |
| `--value=<number>` | whole number, 1 or more | none, must be given with a normal check | Tries this one of the `values_micro` or `ranges` of the normal check, counted from 1. Only with a normal check |
| `--fail=<number>` | whole number, 1 or more | no transfer fails | Fails this transfer of the operation with -EIO, counted from 1. A number above the count of transfers fails none. Not with a normal check |
| `--detached` | switch | off | Leaves the driver and the emulator alone: no transfer is recorded, and none can fail. Not together with `--fail`, and not with a normal check |
| `--list` | switch | off | Lists the scenarios and the normal checks, and runs none. The other options have no effect |

The program also has the options of `native_sim`, which `--help` shows.

## Output

Each event is one line on the standard output: `@ `, and then a JSON object. Other lines are for people, also those that Zephyr starts with `@ ` and no object. For a scenario, the lines come in this order: one `prepared`, one `transfer` for each transfer of the operation, one `operated`, one `retried` if the operation was done again, one `checked`. After `operated`, no transfer fails any more, and none is reported. For a normal check, there is one `value_set`, and then one `value_read`. With `--list`, there is one `built`, and then, for each part, one `scenario` for each of its scenarios and one `normal_check` for each of its normal checks.

| Event | When |
|---|---|
| `prepared` | The driver and the device are ready, just before the operation |
| `transfer` | A transfer of the operation is over |
| `operated` | The operation is over |
| `retried` | The operation returned an error, puts the settings of the device back, and was done again |
| `checked` | The next thing that an application does is over. For a sensor, it has another temperature than before, and the driver has read it. For a memory, the driver has written other bytes and read them back. For a check of the clock MCP7940N, it was done once more |
| `value_set` | The sensor of a normal check has its value, or the memory is filled with other bytes than the driver is to write. Before the value, the sensor had another one. The driver has not run yet |
| `value_read` | The driver has read the value of a normal check, or has written the range and read it back |
| `built` | `--list` was given. What the program was built for |
| `scenario` | `--list` was given. A scenario that the program can run |
| `normal_check` | `--list` was given. A normal check that the program can run |

| Field | Events | Type and unit | Meaning |
|---|---|---|---|
| `value_micro` | `prepared`, `operated`, `checked`, `value_set`, `value_read` | whole number, millionths of a degree Celsius, or `null` | The value that the driver gives to an application. In `value_set`, the value that the device was given. `null` when the driver gives no value, such as that of a memory |
| `before_micro` | `value_set` | whole number, millionths of a degree Celsius, or `null` | The value that the device had before. A driver that does not wait for a measurement on request reads this one. `null` for a memory |
| `data` | `prepared`, `operated`, `checked`, `value_set`, `value_read` | text, [bytes](#bytes) | The bytes that the driver gives to an application. In `value_set`, the bytes that the driver is to write. Empty when it reads no bytes |
| `state` | `prepared`, `operated`, `retried`, `checked` | list of [areas](#bytes) | Has another meaning within `conversion`, see there. What the driver can change in the device, read from the emulator and not through the bus. For the P3T1755 and the ADT7420, the configuration register. For the MCP7940N, the register of the weekday, which also has the bits of the battery, and the whole memory. For the AT24, the whole memory. Empty for the SB-TSI, because its driver changes nothing |
| `conversion` | `prepared`, `operated`, `checked`, `value_read` | object, or `null` | How far a measurement on request was when the driver last read the value from the device. Its `state` is `none` (no conversion had started), `running`, `stopped` (the driver stopped it before its end), or `finished`. `null` when the device measures all the time, or when its emulator does not know |
| `after_us` | in `conversion` | whole number, microseconds, or `null` | The time from the start of the conversion to the reading. `null` when the `state` is `none` |
| `needs_us` | in `conversion` | whole number, microseconds | How long the conversion takes at most, as the datasheet says |
| `number` | `transfer` | whole number from 1 | The place of the transfer in the operation |
| `address` | `transfer` | whole number | The address of the device on the bus. In an area, [something else](#bytes) |
| `direction` | `transfer` | `read` or `write` | `read` when any part of the transfer reads |
| `first_byte` | `transfer` | whole number from 0 to 255, or -1 | The first byte that the driver writes, usually the number of a register. -1 when the transfer does not start with a write |
| `length` | `transfer`, `normal_check` | whole number, bytes | The bytes of the transfer without `first_byte`. In `ranges`, the bytes of the range |
| `result` | `transfer`, `operated`, `retried`, `checked`, `value_read` | whole number | What the driver received for the transfer, or returned for the operation or the reading: 0, or a negative error number |
| `duration_ms` | `operated` | whole number, milliseconds | How long the operation took, in the time of the simulation, which has steps of 0.1 ms, without the part of a millisecond at the end. Waiting costs no real time |
| `zephyr` | `built` | text | The version of Zephyr, such as `4.5.1` |
| `board` | `built` | text | The board, such as `native_sim/native/64` |
| `uninitialized` | `built` | `zero` or `pattern` | [What uninitialized variables have](#builds) |
| `name` | `scenario`, `normal_check` | text | The name for `--scenario` |
| `device` | `scenario`, `normal_check` | text | The name of the device that is used, from the devicetree |
| `expected_micro` | `scenario` | whole number, millionths of a degree Celsius, or `null` | The `value_micro` of `operated` when no transfer fails and the driver is right |
| `expected_state` | `scenario` | list of [areas](#bytes) | The bytes of `state` that the operation has to leave when no transfer fails and the driver is right. Empty when it has to change nothing |
| `expected_data` | `scenario` | text, [bytes](#bytes) | The `data` of `operated` in the same case |
| `restores_state` | `scenario` | `true` or `false` | `true` when the operation puts the settings of the device back, such as a resume. Only then can there be a `retried`, and the last `state` counts |
| `checked_result` | `scenario` | whole number | The `result` of `checked` when the driver is right. Not always 0: the checks of the MCP7940N return 1 when there is nothing left to do |
| `checked_micro` | `scenario` | whole number, millionths of a degree Celsius, or `null` | The `value_micro` of `checked` when the driver is right |
| `checked_data` | `scenario` | text, [bytes](#bytes) | The `data` of `checked` when the driver is right |
| `bytes` | In each [area](#bytes) | text, [bytes](#bytes) | What the area has |
| `step_micro` | `normal_check` | whole number, millionths of a degree Celsius | The smallest step of the device. The emulator may round a value to a step. 0 for a memory |
| `values_micro` | `normal_check` | list of whole numbers, millionths of a degree Celsius | The values that `--value` chooses from. Empty for a memory |
| `ranges` | `normal_check` | list of objects | The ranges of the memory that `--value` chooses from, each with its `offset` and its `length`. Empty for a sensor |
| `offset` | `normal_check` | whole number | In `ranges`, the first byte of the range, counted from 0 at the start of the memory |

A transfer is one request of the driver to the I2C controller, also when it writes the number of a register and then reads.

### Bytes

Bytes are a text with two digits from `0` to `f` for each byte, such as `08a0` for two bytes. An area is an object with the `address` of its first byte in the device, such as the number of a register, and its `bytes`.

## Builds

A local variable that the driver never sets has whatever was there before, and the compiler and the machine decide what that is. A driver that uses it can look right by chance. The build option `UNINITIALIZED` fills all of them instead: with 0 (`zero`, the default), or with bytes that are not 0 (`pattern`). [The sweep](../specs/F02-sweep.md) tries both.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | The scenario or the normal check ran to its end, or the list is complete. The operation or the reading itself may have returned an error |
| 1 | The program could not run the scenario or the normal check: the preparation failed, the emulator does not take the value, the driver gave no value, the emulator returned -ENOSYS, or `native_sim` does not know an option |
| 2 | An option is missing or wrong, or does not go with the others |

With every other code, the program crashed. A message says why the program stopped. With each code other than 0, and when somebody kills the program, the report is not whole. Its `transfer` lines are still right: each is written before the driver gets the result of the transfer. The last line may lack its end, and does not count then.

## What compatibility does not cover

[Versions and compatibility](../rules.md#versions-and-compatibility) does not cover this interface. Both sides are in this repository, and can change together in every version. Use a program only with the version of the tool that built it.
