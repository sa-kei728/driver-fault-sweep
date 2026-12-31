# Interface: the Definition of a Part

[日本語](../ja/interfaces/part-definition.md)

A definition says how a part with registers on I2C behaves, as its data sheet describes it. The tool makes the emulator of the part from it. The file is YAML, in `app/parts/`. [`app/parts/p3t1755.yaml`](../../app/parts/p3t1755.yaml) is the one of the P3T1755.

Take every value from the data sheet, and none from the driver. A mistake of the driver would otherwise be in the emulator too, and the driver would pass.

## Items

Every item is required, unless the table says something else, and no other item is allowed. A name starts with a small letter, and has only small letters, digits, and `_`.

| Item | Value | Meaning |
|---|---|---|
| `part` | text | The `compatible` of the devicetree, such as `nxp,p3t1755` |
| `source` | text | The data sheet, with its revision |
| `registers` | a list of names, at most 16 | The registers |
| `fields` | a list of names | The bits that have a meaning for the behavior, or that always read as 0 |
| `channels` | a list of names | The values that the part measures |
| `behavior` | `continuous` and `one_shot` | When the part measures |

Each entry of the last four has the item `from`: the place in the data sheet, such as `Table 13`.

### `registers`

| Item | Value | Meaning |
|---|---|---|
| `addr` | whole number, 0x00 to 0xFF | The number that chooses the register. Each only once |
| `bytes` | 1 or 2 | The length. With 2, the byte with the higher bits comes first |
| `access` | `ro` or `rw` | `ro`: the driver can only read it |
| `reset` | whole number that fits the length | The value after the power is on |

### `fields`

| Item | Value | Meaning |
|---|---|---|
| `reg` | the name of a register | Where the bits are |
| `bit` | whole number | Which bit, counted from 0 at the lowest. With `bits`, the lowest of them |
| `bits` | whole number, 1 to 16, not required | The count of bits. Without it, one |
| `reads` | 0, not required | The bits always read as 0, whatever was written |

### `channels`

| Item | Value | Meaning |
|---|---|---|
| `reg` | the name of a register | Where the value is |
| `pos` | whole number | The lowest bit of the value |
| `bits` | whole number, 1 to 16 | The count of bits |
| `signed` | `true` or `false` | `true`: two's complement |
| `lsb` | number above 0, at most 6 decimal places | What one step means, such as 0.0625 °C |

### `behavior`

A condition is one bit and its value, such as `{sd: 1}`. A field with more than one bit cannot be in it.

| Item | In | Value | Meaning |
|---|---|---|---|
| `when` | both | a condition | The mode in which this holds |
| `update` | both | the name of a channel, the same in both | What the part measures |
| `start` | `one_shot` | a condition | What a write needs to start a conversion |
| `after_us` | `one_shot` | whole number, 1 to 1000000 | How long a conversion takes, in microseconds. Take the longest time of the data sheet, not the typical one |

All conditions are about bits of the same register.

## How the emulator behaves

- The first byte that is written chooses the register. The choice stays for the next transfers.
- In the mode `continuous`, the register of the channel always has the value of the moment.
- In the mode `one_shot`, a write with the bit of `start` starts a conversion. Until `after_us` has passed, the register keeps its old value. Then it gets the value that is set at that time.
- A transfer fails with -EIO when it uses a register that the definition does not have, writes to a register with `ro`, or has another length than the register.

Where a data sheet is silent, the emulator takes the stricter side, so that no driver passes because of a guess:

- A new start during a conversion starts it again from the beginning.
- Any other write to the register of the mode during a conversion ends it without a result.
- In the mode `continuous`, the bit of `start` starts nothing.

## Mistakes

The build runs `driver_fault_sweep/part.py <definition> <folder>`. When the definition has mistakes, it shows one line for each, with the place of the item, writes no file, and ends with 1. The build then stops.

```
registers.conf.from: missing. It has to be the place in the data sheet
behavior.one_shot.after: unknown item
```

These are mistakes: an item that is missing, unknown, or there twice, a value that does not fit the tables above, a name that is not defined, two registers with the same `addr`, a bit outside its register, and a condition about more than one bit.

## What it cannot describe

It covers sensors with one value and two modes: continuous, and one conversion at a time. It has no words for interrupts, pages of registers, checksums, or a register that changes when it is read. Emulators that somebody wrote by hand serve the other parts.

## What compatibility does not cover

[Versions and compatibility](../rules.md#versions-and-compatibility) covers the items, their meaning, and how the emulator behaves. The wording of the messages about mistakes, `part.py` itself, and the files that it writes can change in every version.
