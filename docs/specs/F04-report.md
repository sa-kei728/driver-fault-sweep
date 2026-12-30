# F04: Show the Results

[日本語](../ja/specs/F04-report.md)

## Why

Whoever writes a driver has to see at once which transfer it handles wrongly, and has to be able to try just that one again. A CI has to know whether the driver or the test has a problem. This feature shows the results of [the judgement](F03-judgement.md) for both.

It fulfils REQ-026 to REQ-030, REQ-045, REQ-053, REQ-054, and REQ-067 to REQ-069 in `docs/requirements.md`.

## Behavior

[The interface of the command](../interfaces/command.md) describes the options, the table, the JSON file, and the exit codes. In addition:

- The failed transfers and the normal checks share one table and one file, but are counted apart. Otherwise many passed normal checks would hide how few transfers failed, and the other way round.
- The table names the builds in which a pair did not pass, and only the JSON file has the results of each build. A line for each build would show most pairs twice.
- The table comes before the JSON file is written, so a problem with the file does not hide the results.
- What could not be tested counts more than what failed. Otherwise a CI would blame the driver for a problem of the test, or miss that a part was never tried.
- A scenario that [the driver kept from starting](F02-sweep.md#behavior) does not count as something that could not be tested. The normal check that failed already gives the exit code 1, and so a CI sees a problem of the driver.
- When a driver read a value too early, the reason has the time that it waited and the time that the device needs, so that the difference is easy to see.
- When no pair was tried at all, the exit code is 2 and not 0, because nothing was shown to work.
- An error in the tool itself also ends with 2. Python alone would end with 1, which means that the driver failed.
- The program reports the board, the version of Zephyr, and the device of each scenario, from its own build. So the results cannot name other conditions than those that were tested.

## Parts

| Part | Knows about the device |
|---|---|
| `driver_fault_sweep/report.py`: the table and the exit code | No |
| `driver_fault_sweep/record.py`: the JSON | No |
| `driver_fault_sweep/trials.py`: the result of a pair in all builds together, and the builds in which it did not pass | No |
| `driver_fault_sweep/__main__.py`: the options, and the order of the steps | No |
| `app/src/main.c`: reports what it was built for with `--list` | No |

## Acceptance

F04-1 to F04-12 in `docs/requirements.md`. Their tests are in `tests/native_sim/test_command.py`, `tests/native_sim/test_broken_drivers.py`, and `tests/test_report.py`, and [the development environment](../development.md) says how to run them.
