# Development Environment

[日本語](ja/development.md)

How to prepare Zephyr, try its drivers of the P3T1755, the ADT7420, the SB-TSI, the memory of the MCP7940N, and the AT24, and run its handwritten tests of the P3T1755 driver and the tests of this tool. No board and no Zephyr SDK are needed: the compiler of Ubuntu builds the tests, and they run as a normal program (`native_sim/native/64`).

## Prepare

You need Ubuntu 24.04 and about 2 GB of free space.

1. Install the packages. Only this step needs administrator rights.

   ```sh
   sudo apt-get install git cmake ninja-build gcc device-tree-compiler patch python3-venv
   ```

2. Prepare Zephyr v4.5.1. This creates the folder `driver-fault-sweep-zephyr` in your home folder, with Zephyr, `west`, and the Python packages. Outside that folder, only caches in your home folder change, such as the one of `pip`. The command stops when the folder exists.

   ```sh
   python3 scripts/zephyr.py setup
   ```

To start again, remove the folder and repeat step 2. For another place, add `--workspace <folder>` to this command and to those below.

## Try the driver

```sh
python3 scripts/zephyr.py sweep
```

This builds a program with the unmodified drivers, fails each of their bus transfers in turn, and shows the results. It needs no administrator rights. [The interface of the command](interfaces/command.md) describes the options, the table, and the exit codes.

Some drivers fail, so this ends with the exit code 1. The CI also gives it the list of what the drivers do on purpose, and the list of their known problems. It then ends with 0, as long as nothing else is found:

```sh
python3 scripts/zephyr.py sweep --exemptions app/exemptions.json --known-problems app/known-problems.json
```

## Run the handwritten tests

```sh
python3 scripts/zephyr.py handwritten-tests
```

The builds go to `build/`. For another place, add `--output <folder>`. The command ends with the exit code 1 when one of these is not true, and with 2 when Zephyr or a tool is missing:

- Exactly 11 tests ran on `native_sim/native/64`, and all passed.
- The version of Zephyr is v4.5.1.
- `git status` shows no change in the source of Zephyr.

## Run the tests of the tool

```sh
python3 scripts/zephyr.py tool-tests
```

This builds the program in `app/` with the unmodified drivers of Zephyr, with the broken ones from `tests/native_sim/broken_drivers/`, and with the corrected ones from `tests/native_sim/corrected_drivers/`, runs it, and checks the acceptance criteria. The tests are in `tests/native_sim/`. `--workspace` and `--output` work as above.

For the P3T1755, the program uses the emulator that the build makes from [its definition](interfaces/part-definition.md). The tests also run the 11 handwritten tests of Zephyr with this emulator, and compare its judgements with those of the handwritten one. That is the only use of the handwritten one here.

GitHub Actions runs the setup, tries the driver with the same command, and runs both kinds of tests (`.github/workflows/zephyr.yml`).

## Check the Python code

Ruff checks the style and the complexity of the functions, and mypy checks the types. `pyproject.toml` has their settings, and `requirements-dev.txt` their versions. Install them once, into the folder `.venv` of the repository:

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

Then run them from the root of the repository. GitHub Actions runs the same three commands (`.github/workflows/docs.yml`).

```sh
.venv/bin/ruff check
.venv/bin/ruff format --check
.venv/bin/mypy
```

`.venv/bin/ruff format` corrects the format.

## Why the script does not only call Twister

Twister is the test runner of Zephyr. With Zephyr v4.5.1, two things go wrong without the options that the script adds:

| Without | What happens |
|---|---|
| `--force-platform` | The test allows only the 32-bit board. Twister leaves it out, runs 0 tests, and still ends with the exit code 0 |
| `EXTRA_DTC_OVERLAY_FILE` | Zephyr does not find `boards/native_sim.overlay` for the 64-bit board. The sensors are missing, and the build fails |
