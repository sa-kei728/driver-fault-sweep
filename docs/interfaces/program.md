# Interface: the Program on native_sim

[日本語](../ja/interfaces/program.md)

The part in C (`app/`) runs a driver and reports what happened. The part in Python (`driver_fault_sweep/program.py`) builds it, runs it, and reads the report. This document is the agreement between the two. The program does not judge anything.

One start runs one scenario, or lists them. `docs/requirements.md` describes the scenarios.

## Options

| Option | Type | Default | Meaning |
|---|---|---|---|
| `--scenario=<name>` | text | none, must be given without `--list` | The scenario to run: one of the names that `--list` gives |
| `--fail=<number>` | whole number, 1 or more | no transfer fails | Fails this transfer of the operation with -EIO, counted from 1. A number above the count of transfers fails none |
| `--detached` | switch | off | Leaves the driver and the emulator alone: no transfer is recorded, and none can fail. Not together with `--fail` |
| `--list` | switch | off | Lists the scenarios and runs none. The other options have no effect |

The program also has the options of `native_sim`, which `--help` shows.

## Output

Each event is one line on the standard output: `@ `, and then a JSON object. Other lines are for people, also those that Zephyr starts with `@ ` and no object. The lines come in this order: one `prepared`, one `transfer` for each transfer of the operation, one `operated`, one `retried` if the operation was done again, one `checked`. After `operated`, no transfer fails any more, and none is reported. With `--list`, there is only one `built`, and then one `scenario` for each scenario.

| Event | When |
|---|---|
| `prepared` | The driver and the device are ready, just before the operation |
| `transfer` | A transfer of the operation is over |
| `operated` | The operation is over |
| `retried` | The operation returned an error, puts the settings of the device back, and was done again |
| `checked` | The device has another value than before, and the driver has read it |
| `built` | `--list` was given. What the program was built for |
| `scenario` | `--list` was given. A scenario that the program can run |

| Field | Events | Type and unit | Meaning |
|---|---|---|---|
| `value_micro` | `prepared`, `operated`, `checked` | whole number, millionths of a degree Celsius | The value that the driver gives to an application |
| `state` | `prepared`, `operated`, `retried` | whole number | What the driver has set in the device, read from the emulator. For the P3T1755, the configuration register |
| `number` | `transfer` | whole number from 1 | The place of the transfer in the operation |
| `address` | `transfer` | whole number | The address of the device on the bus |
| `direction` | `transfer` | `read` or `write` | `read` when any part of the transfer reads |
| `first_byte` | `transfer` | whole number from 0 to 255, or -1 | The first byte that the driver writes, usually the number of a register. -1 when the transfer does not start with a write |
| `length` | `transfer` | whole number, bytes | The bytes of the transfer without `first_byte` |
| `result` | `transfer`, `operated`, `retried`, `checked` | whole number | What the driver received for the transfer, or returned for the operation or the reading: 0, or a negative error number |
| `duration_ms` | `operated` | whole number, milliseconds | How long the operation took, in the time of the simulation, which has steps of 10 ms. Waiting costs no real time |
| `zephyr` | `built` | text | The version of Zephyr, such as `4.5.1` |
| `board` | `built` | text | The board, such as `native_sim/native/64` |
| `name` | `scenario` | text | The name for `--scenario` |
| `device` | `scenario` | text | The name of the device that the scenario uses, from the devicetree |
| `expected_micro` | `scenario` | whole number, millionths of a degree Celsius | The `value_micro` of `operated` when no transfer fails and the driver is right |
| `restores_state` | `scenario` | `true` or `false` | `true` when the operation puts the settings of the device back, such as a resume. Only then can there be a `retried`, and the last `state` counts |
| `checked_micro` | `scenario` | whole number, millionths of a degree Celsius | The `value_micro` of `checked` when the driver is right |

A transfer is one request of the driver to the I2C controller, also when it writes the number of a register and then reads.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | The scenario ran to its end, or the list is complete. The operation itself may have returned an error |
| 1 | The program could not run the scenario: the preparation failed, the driver gave no value, the emulator returned -ENOSYS, or `native_sim` does not know an option |
| 2 | An option is missing or wrong |

With every other code, the program crashed. A message says why the program stopped. With each code other than 0, and when somebody kills the program, the report is not whole. Its `transfer` lines are still right: each is written before the driver gets the result of the transfer. The last line may lack its end, and does not count then.
