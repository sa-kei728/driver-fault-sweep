# F06: Run It with One Command

[日本語](../ja/specs/F06-one-command.md)

## Why

A test with many steps is a test that nobody runs. One command builds the program and shows the results. The CI uses the same command, so that nobody has to look for a difference between the two.

It fulfils REQ-034 to REQ-036 and REQ-047 in `docs/requirements.md`, and REQ-028 for a build that fails.

## Behavior

[The interface of the command](../interfaces/command.md) describes the options and the exit codes. In addition:

- The command builds each time. What did not change since the last build in the folder is not compiled again.
- It makes [both builds](F02-sweep.md#behavior) at the same time, each in its own folder, and gives both to the tool.
- It takes the options of the tool as they are, and hands them on. So a new option of the tool works here too.
- A build that fails, or a missing Zephyr, ends with 2. With 1, a CI would blame the driver.
- What the command says about the build goes to the error output. The output has only the results.
- The CI gives the command two lists. With [the exemptions](../interfaces/command.md#exemptions), `app/exemptions.json`, what a driver does on purpose passes. With [the known problems](../interfaces/command.md#known-problems), `app/known-problems.json`, the check fails at a new problem, and also when a known one is gone. Without the lists, the command ends with 1 for these too.
- Only the packages of Ubuntu need administrator rights, once, when the environment is prepared. The command itself needs none, and no board.

## Parts

| Part | Knows about the device |
|---|---|
| `scripts/zephyr.py`: finds Zephyr, starts the build, and calls the tool | Yes: only which test of Zephyr has to be there |
| `driver_fault_sweep/program.py`: builds the program | No |
| `.github/workflows/zephyr.yml`: calls the same command, with both lists | No |
| `app/exemptions.json`: what the unmodified drivers do on purpose, with the reasons | Yes |
| `app/known-problems.json`: the known problems of the unmodified drivers | Yes |

## Acceptance

F06-1 to F06-4 in `docs/requirements.md`. Their tests are in `tests/native_sim/test_one_command.py`, those of the known problems in `tests/native_sim/test_command.py` and `tests/test_failure_lists.py`, and [the development environment](../development.md) says how to run them. The tests expect the same judgements on every computer, and they run on the computer of a developer and in the CI.
