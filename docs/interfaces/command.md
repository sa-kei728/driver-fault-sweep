# Interface: the Command

[日本語](../ja/interfaces/command.md)

```sh
python3 scripts/zephyr.py sweep [--workspace FOLDER] [--output FOLDER] [OPTIONS]
```

It builds the program with the drivers of Zephyr as they are, fails each transfer of the drivers in turn, tries some values without a fault, shows a table, and ends with an exit code that a CI can use. It builds and tries two programs, which differ only in [what uninitialized variables have](program.md#builds). Prepare Zephyr once before, as [the development environment](../development.md) says. The command works from any folder.

To try a program that is already built, such as one with a changed driver, run this in the folder of this repository:

```sh
python3 -m driver_fault_sweep PROGRAM [PROGRAM ...] [--scenario NAME [--fail K]] [--json FILE] [--exemptions FILE] [--known-problems FILE]
```

Both show the same table and end with the same exit codes. `PROGRAM` is described by [its own interface](program.md). `sweep` leaves its two in `sweep-zero/zephyr/zephyr.exe` and `sweep-pattern/zephyr/zephyr.exe` in the output folder, and `python3 scripts/zephyr.py tool-tests` leaves one for each broken driver, such as `tool-tests/retries/zephyr/zephyr.exe`. Leave a program in the folder where it was built, because the devicetree is read from there.

## Options

| Option | Type | Default | Meaning |
|---|---|---|---|
| `PROGRAM` | path | none, must be given | The program that runs the driver on `native_sim`. Give a second one that fills uninitialized variables in the other way, and both are tried and judged together. Not for `sweep` |
| `--workspace` | path | `driver-fault-sweep-zephyr` in the home folder | The folder of Zephyr. Only for `sweep` |
| `--output` | path | `build` in the repository | The folder for the build. Only for `sweep` |
| `--scenario` | text | all scenarios and normal checks | Tries only this scenario, or only this [normal check](../specs/F03-judgement.md#normal-checks) with all its values |
| `--fail` | whole number, 1 or more | each transfer in turn | Fails only this transfer. Needs `--scenario`, and not with a normal check |
| `--json` | path | no file | Writes the results and the records of all runs to this file, and replaces it if it exists |
| `--exemptions` | path | no exemptions | Reads [the failures that are on purpose](#exemptions) from this file |
| `--known-problems` | path | no list | Reads [the problems that are already known](#known-problems) from this file, and fails only at a difference |

With `--scenario` and `--fail`, the run without a fault is still done first, because the judgement compares with it.

## Exit Codes

| Code | Meaning |
|---|---|
| 0 | All pairs passed, apart from exempt failures. With `--known-problems`: exactly the problems of the list were found |
| 1 | At least one pair failed without an exemption, and everything could be tested, except for scenarios that the driver itself kept from starting (`NOT TRIED`). With `--known-problems`: there was a new problem, or one of the list was not found |
| 2 | Something could not be tested: a scenario was not ready although the normal checks of its device passed, the device of a normal check did not take the value, a transfer never came or did not fail, there was no pair at all, the options were wrong, two programs did not belong together, an exemption or a known problem was wrong, the devicetree could not be read, the program did not start, a tool or Zephyr is missing, the build failed (its output says why), or the JSON file could not be written. It is 2 also when a pair failed as well |

## Table

The first line names the devices that were tried, the board, the version of Zephyr, and how uninitialized variables were filled. A short table with all I2C devices follows. Then each pair has one line. A pair is a scenario with a failed transfer, or a normal check with a value or a range of a memory. With two programs, a pair is still one line and counts once, and it passes only when it passes in both. After them come a short table that counts the pairs of each part, and two lines that count all of them: one for the failed transfers, and one for the normal checks. The columns are for people and can change. Programs read the JSON file.

- The first table has the enabled devices on the emulated I2C buses, from the devicetree of the build, with their addresses, scenarios, and normal checks. `not supported` is a device without any of them. It was not tried, and does not change the exit code.
- `k` is the place of the failed transfer in the operation, counted from 1.
- `Returned` is what the operation or the reading returned, and `-` when it did not come back.
- `Error return`, `Recovery`, `Time`, and `Remaining value` are the four items of [the judgement](../specs/F03-judgement.md). `Normal` is the judgement of a normal check. An item that does not belong to the pair is `-`. What failed is in capitals, and `Reason` says why. `exempt` is a failure that is on purpose.
- `Failed in` names the builds in which the pair did not pass, `zero`, `pattern`, or both, and is `-` when it passed. When the two builds differ in another column, it shows both, such as `zero: -5, pattern: 0`.
- A normal check has `none` and its value under `Failed transfer`, such as `none, value -10.5`, or its range, such as `none, 1 byte at the offset 63`.
- A scenario without transfers has one line with `nothing to fail`. It is no pair, and does not count as passed.
- A scenario that is wrong without a fault has one line with `NOT READY`. So does a value of a normal check that the device did not take. A pair whose transfer never came, or did not fail, has `TEST ERROR`. None of these says anything about the driver.
- A scenario has one line with `NOT TRIED` when it is wrong without a fault, and the driver also fails a normal check of the same device. `Reason` names this check. Here the driver is why its transfers were not failed. The normal checks of such a device are always tried, also with a `--scenario` that leaves them out.
- When a driver read the value of a measurement on request before its end, `Reason` has the time from the start of the conversion to the reading, and the time that the conversion needs. When no conversion had started, it says so.
- The table of the parts has one line for each kind of part, also when it has several addresses. `4 of 5 passed` is 4 of the 5 pairs that were tried.
- After the counts come the exemptions with their reasons, and how many there are. Those that were not needed, because nothing failed there, are apart. Exemptions of pairs that were not tried are left out.
- With `--known-problems`, the known problems that were found come last, then those that were not found, and then the new ones. A part without an entry is left out.

## Exemptions

A driver may do something on purpose that counts as a failure, such as reading once more instead of returning the error. The list says so, in a JSON file in UTF-8. [`app/exemptions.json`](../../app/exemptions.json) is the list for the unmodified drivers. The form is:

```json
{
  "exemptions": [
    {
      "scenario": "SC-1",
      "number": 1,
      "transfer": "0x48 read 2 bytes, first byte 0x00",
      "item": "error_return",
      "reason": "The driver reads the temperature once more on purpose"
    }
  ]
}
```

| Field | Type | Meaning |
|---|---|---|
| `scenario` | text | The scenario |
| `number` | whole number | The failed transfer, `k` in the table |
| `transfer` | text | The words under `Failed transfer` in the table, copied as they are |
| `item` | `error_return`, `recovery`, `time`, or `remaining_value` | The one item that may fail. The others still count |
| `reason` | text | Why this is on purpose. It must not be empty |

All fields must be there, and no others. The command ends with code 2 and names each exemption that is wrong when

- a field is missing or has the wrong type, the reason is empty, or the same exemption is there twice. Then nothing is tried.
- the scenario does not exist, or the transfer with this number is not there or is another one. The driver has changed, and the exemption could hide something else. No table is shown. Scenarios that were not tried or not ready are not compared.

An exemption that is not needed any more is no error. The table lists it apart, so that you can remove it.

## Known Problems

A problem of a driver that nobody has corrected yet is no exemption: nobody wants it, and the table has to show it. But a CI that fails each time because of it hides the next problem. The list says which problems are known, and the command ends with 0 as long as exactly those are found. [`app/known-problems.json`](../../app/known-problems.json) is the list for the unmodified drivers.

The file has the same form as [the exemptions](#exemptions), with the name `known_problems` instead of `exemptions`, and the same mistakes end with code 2. The `reason` says what is wrong in the driver. The differences are:

- A known problem stays `FAILED` in the table, and its pair does not count as passed.
- A known problem that was not found ends with 1, so that somebody removes it from the list. An exempt failure is not found.
- A failed normal check is always a new problem. The list has no place for it.
- A problem of a pair that was not tried is not compared.
- An item that was not judged is a new problem when nothing of its pair failed in the same build, apart from exempt failures. The list has no place for it.
- A problem that is there in only one of the two builds is the same problem, and is found. The `reason` can say which build it is.

## JSON File

One object in UTF-8. A field without a value is `null`.

| Field | Type | Meaning |
|---|---|---|
| `format` | whole number | [The number of the format](#number-of-the-format), now `3` |
| `zephyr` | text | The version of Zephyr |
| `board` | text | The board that the program was built for |
| `builds` | array of texts | How the programs fill uninitialized variables: `zero`, `pattern`, or both, in the order of the programs |
| `devices` | array of objects | All enabled devices on the emulated I2C buses, tried or not |
| `scenarios` | array of objects | The scenarios that were tried |
| `normal_checks` | array of objects | The normal checks that were tried |
| `exemptions` | array of objects | The exemptions of the pairs that were tried, with the fields of [the list](#exemptions) and `used`: true when there was a failure to exempt |
| `known_problems` | array of objects or `null` | The known problems of the pairs that were tried, with the fields of [the list](#known-problems) and `found`: true when it was found. `null` without `--known-problems` |

Each device:

| Field | Type | Meaning |
|---|---|---|
| `name` | text | The name in the devicetree, such as `p3t1755@48` |
| `address` | whole number | The address on the bus |
| `scenarios` | array of texts | The names of all its scenarios, tried or not. Empty when it has none |
| `normal_checks` | array of texts | The names of all its normal checks, tried or not. Empty when it has none |

Each scenario:

| Field | Type | Meaning |
|---|---|---|
| `name` | text | The name for `--scenario` |
| `device` | text | The device in the devicetree |
| `builds` | array of objects | One for each of the programs |
| `pairs` | array of objects | One for each transfer that was to fail |

Each build of a scenario:

| Field | Type | Meaning |
|---|---|---|
| `uninitialized` | `zero` or `pattern` | The program |
| `status` | `swept`, `nothing to fail`, `not ready`, or `not tried` | Whether its transfers were failed. `not tried` when the driver also failed a normal check of the same device |
| `reason` | text | Why it was not ready, with the output of the program. For `not tried`, the first line names the normal checks that failed. Empty otherwise |
| `baseline` | run or `null` | The run without a fault. `null` when it did not end |

Each pair:

| Field | Type | Meaning |
|---|---|---|
| `number` | whole number from 1 | The transfer that was to fail |
| `verdict` | `passed`, `failed`, or `test error` | All builds together: the worst of them. `test error` is worse than `failed` |
| `failed_in` | array of texts | The builds in which it did not pass |
| `builds` | array of objects | One for each of the programs that came to this pair |

Each build of a pair:

| Field | Type | Meaning |
|---|---|---|
| `uninitialized` | `zero` or `pattern` | The program |
| `verdict` | `passed`, `failed`, or `test error` | All items together. `passed` only when each item passed or was exempt |
| `judgements` | object | `error_return`, `recovery`, `time`, and `remaining_value`, each with a `verdict` (`passed`, `failed`, `exempt`, or `not judged`) and a `reason`. Empty for a test error |
| `value_is_right` | true, false, or `null` | Whether the value was right although the operation returned no error. `null` when it returned an error or did not come back |
| `outcome` | `finished`, `killed`, `crashed`, or `not failed` | How the run ended. `not failed`: the transfer never came, or did not fail |
| `reason` | text | How the program ended, with its output. Empty when it finished |
| `run` | run | What happened, as far as it came |

Each normal check:

| Field | Type | Meaning |
|---|---|---|
| `name` | text | The name for `--scenario` |
| `device` | text | The device in the devicetree |
| `step_micro` | whole number, millionths of a degree Celsius | The smallest step of the device. 0 for a memory |
| `pairs` | array of objects | One for each value or range |

Each pair of a normal check:

| Field | Type | Meaning |
|---|---|---|
| `number` | whole number from 1 | The place of the value or the range in the normal check |
| `value_micro` | whole number, millionths of a degree Celsius, or `null` | The value that the device was to have. `null` for a memory |
| `range` | object or `null` | The `offset` and the `length` of the range that the driver was to write. `null` for a sensor |
| `verdict` | `passed`, `failed`, or `not ready` | All builds together: the worst of them. `not ready` is worse than `failed` |
| `failed_in` | array of texts | The builds in which it did not pass |
| `builds` | array of objects | One for each of the programs |

Each build of a pair of a normal check:

| Field | Type | Meaning |
|---|---|---|
| `uninitialized` | `zero` or `pattern` | The program |
| `verdict` | `passed`, `failed`, or `not ready` | `not ready`: the device did not take the value |
| `judgement` | object or `null` | The `verdict` (`passed` or `failed`) and its `reason`. `null` when it is not ready |
| `outcome` | `finished`, `killed`, `crashed`, or `not set` | How the run ended. `not set`: it ended before the device had the value |
| `reason` | text | How the program ended, with its output. Empty when it finished |
| `run` | object | `was_set` has the `value_micro` that the device was given and the `before_micro` that it had before, or the `data` that the driver was to write. `read` has the `result`, the `value_micro`, and the `data` of the driver, and the `conversion`. Each is `null` when the run did not come to it |

The run of a scenario has `before`, `transfers`, `operated`, `retried`, and `checked`. Their fields are those of [the program](program.md), with two differences: `operated.after` and `checked.after` hold the `value_micro`, the `state`, the `data`, and the `conversion` after the operation, and a transfer without a `first_byte` has `null` there.

### Number of the Format

The number is apart from the version of the tool. It goes up when a program that reads the older form would read the new one wrongly or stop: a field goes away, or gets another name, type, unit, or meaning, or a field with a fixed list of values gets a new value. A new field alone does not raise it, so ignore the fields that you do not know. Refuse a file with a number that you do not know.

| Number | Written by | How to tell |
|---|---|---|
| 1 | `v0.1.0` | No `format`, and no `builds` at the top |
| 2 | `v0.2.0` | No `format`, but `builds` at the top |
| 3 | Later versions | `format` is `3` |

From 2 to 3, the `status` of a scenario can also be `not tried`.

No program in this repository reads the file, so there are no samples of older forms here. The lists of [exemptions](#exemptions) and of [known problems](#known-problems) are settings that a person writes. They have no number.

## What Compatibility Does Not Cover

[Versions and compatibility](../rules.md#versions-and-compatibility) covers what this document describes, except for these. They can change in every version:

- The wording and the layout of the table and of the messages, also the text of each `reason` in the JSON file. A program reads the exit code and the other fields instead.
- The files in the output folder, except for the programs that are named at the top.
- The other commands of `scripts/zephyr.py`, and the modules and functions in Python. They are for the work on this tool.

New parts, scenarios, and normal checks are new features. A driver that passed can fail one of them.
