# Interface: the Command

[日本語](../ja/interfaces/command.md)

```sh
python3 scripts/zephyr.py sweep [--workspace FOLDER] [--output FOLDER] [OPTIONS]
```

It builds the program with the driver of Zephyr as it is, fails each transfer of the driver in turn, shows a table, and ends with an exit code that a CI can use. Prepare Zephyr once before, as [the development environment](../development.md) says. The command works from any folder.

To try a program that is already built, such as one with a changed driver, run this in the folder of this repository:

```sh
python3 -m driver_fault_sweep PROGRAM [--scenario NAME [--fail K]] [--json FILE] [--exemptions FILE]
```

Both show the same table and end with the same exit codes. `PROGRAM` is described by [its own interface](program.md). `sweep` leaves its program in `sweep/zephyr/zephyr.exe` in the output folder, and `python3 scripts/zephyr.py tool-tests` leaves one for each broken driver, such as `tool-tests/retries/zephyr/zephyr.exe`. Leave a program in the folder where it was built, because the devicetree is read from there.

## Options

| Option | Type | Default | Meaning |
|---|---|---|---|
| `PROGRAM` | path | none, must be given | The program that runs the driver on `native_sim`. Not for `sweep` |
| `--workspace` | path | `driver-fault-sweep-zephyr` in the home folder | The folder of Zephyr. Only for `sweep` |
| `--output` | path | `build` in the repository | The folder for the build. Only for `sweep` |
| `--scenario` | text | all scenarios | Tries only this scenario |
| `--fail` | whole number, 1 or more | each transfer in turn | Fails only this transfer. Needs `--scenario` |
| `--json` | path | no file | Writes the results and the records of all runs to this file, and replaces it if it exists |
| `--exemptions` | path | no exemptions | Reads [the failures that are on purpose](#exemptions) from this file |

With `--scenario` and `--fail`, the run without a fault is still done first, because the judgement compares with it.

## Exit Codes

| Code | Meaning |
|---|---|
| 0 | All pairs passed, apart from exempt failures |
| 1 | At least one pair failed without an exemption, and everything could be tested |
| 2 | Something could not be tested: a scenario was not ready, a transfer never came, there was no pair at all, the options were wrong, an exemption was wrong, the devicetree could not be read, the program did not start, a tool or Zephyr is missing, the build failed (its output says why), or the JSON file could not be written. It is 2 also when a pair failed as well |

## Table

The first line names the devices that were tried, the board, and the version of Zephyr. A short table with all I2C devices follows. Then each pair has one line, and the last line counts them. The columns are for people and can change. Programs read the JSON file.

- The first table has the enabled devices on the emulated I2C buses, from the devicetree of the build, with their addresses and scenarios. `not supported` is a device without a scenario. It was not tried, and does not change the exit code.
- `k` is the place of the failed transfer in the operation, counted from 1.
- `Returned` is what the operation returned, and `-` when it did not come back.
- `Error return`, `Recovery`, and `Time` are the three items of [the judgement](../specs/F03-judgement.md). What failed is in capitals, and `Reason` says why. `exempt` is a failure that is on purpose.
- A scenario without transfers has one line with `nothing to fail`. It is no pair, and does not count as passed.
- A scenario that is wrong without a fault has one line with `NOT READY`. A pair whose transfer never came has `TEST ERROR`. Neither says anything about the driver.
- After the last line come the exemptions with their reasons, and how many there are. Those that were not needed, because nothing failed there, are apart. Exemptions of pairs that were not tried are left out.

## Exemptions

A driver may do something on purpose that counts as a failure, such as reading once more instead of returning the error. The list says so, in a JSON file in UTF-8:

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
| `item` | `error_return`, `recovery`, or `time` | The one item that may fail. The others still count |
| `reason` | text | Why this is on purpose. It must not be empty |

All fields must be there, and no others. The command ends with code 2 and names each exemption that is wrong when

- a field is missing or has the wrong type, the reason is empty, or the same exemption is there twice. Then nothing is tried.
- the scenario does not exist, or the transfer with this number is not there or is another one. The driver has changed, and the exemption could hide something else. No table is shown. Scenarios that were not tried or not ready are not compared.

An exemption that is not needed any more is no error. The table lists it apart, so that you can remove it.

## JSON File

One object in UTF-8. A field without a value is `null`.

| Field | Type | Meaning |
|---|---|---|
| `zephyr` | text | The version of Zephyr |
| `board` | text | The board that the program was built for |
| `devices` | array of objects | All enabled devices on the emulated I2C buses, tried or not |
| `scenarios` | array of objects | The scenarios that were tried |
| `exemptions` | array of objects | The exemptions of the pairs that were tried, with the fields of [the list](#exemptions) and `used`: true when there was a failure to exempt |

Each device:

| Field | Type | Meaning |
|---|---|---|
| `name` | text | The name in the devicetree, such as `p3t1755@48` |
| `address` | whole number | The address on the bus |
| `scenarios` | array of texts | The names of all its scenarios, tried or not. Empty when the device is not supported |

Each scenario:

| Field | Type | Meaning |
|---|---|---|
| `name` | text | The name for `--scenario` |
| `device` | text | The device in the devicetree |
| `status` | `swept`, `nothing to fail`, or `not ready` | Whether its transfers were failed |
| `reason` | text | Why it was not ready, with the output of the program. Empty otherwise |
| `baseline` | run or `null` | The run without a fault. `null` when it did not end |
| `pairs` | array of objects | One for each transfer that was to fail |

Each pair:

| Field | Type | Meaning |
|---|---|---|
| `number` | whole number from 1 | The transfer that was to fail |
| `verdict` | `passed`, `failed`, or `test error` | All items together. `passed` only when each item passed or was exempt |
| `judgements` | object | `error_return`, `recovery`, and `time`, each with a `verdict` (`passed`, `failed`, `exempt`, or `not judged`) and a `reason`. Empty for a test error |
| `value_is_right` | true, false, or `null` | Whether the value was right although the operation returned no error. `null` when it returned an error or did not come back |
| `outcome` | `finished`, `killed`, `crashed`, or `not failed` | How the run ended. `not failed`: the transfer never came |
| `reason` | text | How the program ended, with its output. Empty when it finished |
| `run` | run | What happened, as far as it came |

A run has `before`, `transfers`, `operated`, `retried`, and `checked`. Their fields are those of [the program](program.md), with two differences: `operated.after` holds the `value_micro` and the `state` after the operation, and a transfer without a `first_byte` has `null` there.
