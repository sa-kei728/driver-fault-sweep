# F02: Fail Each Transfer in Turn

[日本語](../ja/specs/F02-sweep.md)

## Why

A handwritten test misses the transfers that nobody thought of. This feature counts the transfers of each scenario and fails every one of them, one in each run. It says how each run went. Whether the driver did well is [the judgement](F03-judgement.md), which builds on this and is not part of it.

It fulfils REQ-006 to REQ-013, REQ-044, and REQ-066 in `docs/requirements.md`.

## Behavior

- Each scenario runs once without a fault. The number of transfers in that run is N, and the sweep then fails transfer 1 to N. One scenario with one number is a pair.
- Each run is a new process, so nothing of one pair is left for the next.
- A scenario ends in one of four ways:

  | Status | When |
  |---|---|
  | `SWEPT` | Each of its transfers failed in one run |
  | `NOTHING_TO_FAIL` | It has no transfer. It counts no pair, so nobody takes it for a success |
  | `NOT_READY` | The run without a fault returned an error, gave another temperature, other bytes, or other settings than the expected ones, also in what follows the operation, or did not come to its end. The sweep leaves its pairs out, because a fault would show nothing, and goes on with the next scenario |
  | `NOT_TRIED` | The same as `NOT_READY`, but the driver also failed a normal check of the same device in the same build. The driver is the reason then, and not the wiring or the test. The normal checks of the device are tried for this, also when nobody chose them |

- A pair ends in one of four ways:

  | Outcome | When |
  |---|---|
  | `FINISHED` | The program came to its end. The operation may have returned an error |
  | `KILLED` | The program still ran after 5 seconds of real time, and was killed with SIGKILL. An endless loop stops the time of the simulation, so no limit inside the program would work |
  | `CRASHED` | The program ended too early, with a signal or an exit code. The reason names it |
  | `NOT_FAILED` | The operation never came to the transfer, or the record shows that the transfer did not fail with -EIO. This is a mistake of the test and says nothing about the driver |

- After `KILLED` and `CRASHED`, the record has what was over by then, and the sweep goes on with the next pair.
- All of this happens twice, with two builds of the program. They differ only in what a local variable has that the driver never set: 0 in `zero`, and bytes that are not 0 in `pattern`. A driver that goes on with such a variable after a failed read can look right in one of them by chance. A pair is still one pair, and passes only when it passes in both.
- The sweep refuses two programs that fill the variables in the same way, or that differ in anything else that they report about themselves. Their results would not belong together.

## Parts

| Part | Knows about the device |
|---|---|
| `driver_fault_sweep/sweep.py`: counts, goes through the pairs, and says how each went | No |
| `driver_fault_sweep/program.py`: the time limit, and the report of a program that did not come to its end | No |
| `driver_fault_sweep/trials.py`: tries each program, and puts the results of the builds together | No |
| `app/src/temperature.c`: the operations of the scenarios, and the temperatures that they expect, for all temperature sensors | Only that it is a temperature sensor |
| `app/src/memory.c`: fills a memory, writes a range, and reads it back | Only that it is a memory |
| `app/src/p3t1755.c`, `app/src/adt7420.c`, `app/src/sb_tsi.c`, `app/src/mcp7940n.c`, `app/src/at24.c`: the scenarios of each part | Yes |

To see what the tool does with a driver that has a fault, `app/CMakeLists.txt` takes a patch as `DRIVER_PATCH`. The patch changes one file of a driver. The build puts it on a copy in its own folder, and builds that copy instead of the file. The source of Zephyr stays as it is. The patches are in `tests/native_sim/broken_drivers/`, and those that correct a driver in `tests/native_sim/corrected_drivers/`.

## Acceptance

F02-1 to F02-11 in `docs/requirements.md`. Their tests are in `tests/native_sim/test_sweep.py`, those of F02-9 and F02-10 in `tests/test_report.py` and `tests/native_sim/test_broken_drivers.py`, that of F02-11 in `tests/native_sim/test_command.py`, and [the development environment](../development.md) says how to run them.
