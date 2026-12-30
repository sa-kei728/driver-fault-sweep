# F01: Fail One Transfer and Record the Transfers

[日本語](../ja/specs/F01-fault-injection.md)

## Why

A driver has code for a failed transfer, but with a working device that code never runs. This feature fails one chosen transfer of an operation, and records all of them. The sweep over all transfers and the judgement build on it, and are not part of it.

It fulfils REQ-001 to REQ-005 in `docs/requirements.md`.

## Behavior

- The driver and the emulator are the ones of Zephyr, unmodified. The build takes them from the source of Zephyr, and this repository has no copy.
- The fault sits between the I2C controller and the emulator of the device. It is there only during the operation. The start of the system, the preparation, and the reading of the result stay outside, and their transfers do not count.
- The chosen transfer returns -EIO to the driver and does not reach the emulator, as if the device had not answered. All other transfers reach the emulator, and the driver receives exactly what the emulator returns.
- Every transfer of the operation is recorded when it is over, also the failed one. [The interface of the program](../interfaces/program.md) lists what the record has.
- Before a scenario with a resume, the configuration register of the device is set to 0, as if the device had lost its power while it was suspended. Without this, the register already has the value that the driver writes, and nobody could see whether the write arrived.

## Parts

| Part | Knows about the device |
|---|---|
| `app/src/i2c_fault.c`: records, chooses the transfer that fails, and fails it. Which transfer fails and how it fails are two functions, so that later versions can change one of them | No |
| `app/src/p3t1755.c`, `app/src/adt7420.c`, `app/src/sb_tsi.c`, `app/src/mcp7940n.c`, `app/src/at24.c`: the scenarios and the normal check of each part, and the functions that prepare the device and read what the driver has changed in it | Yes |
| `app/src/temperature.c`: what all temperature sensors have in common | Only that it is a temperature sensor |
| `app/src/memory.c`: what all memories have in common | Only that it is a memory |
| `app/src/main.c`: the options, and the order of what happens | No |
| `app/src/output.c`: writes the report | No |
| `driver_fault_sweep/program.py`: builds and runs the program, and reads the report | No |

Another device needs its own file like `adt7420.c`, a line in `parts` in `main.c`, and its devices and emulator in `app/CMakeLists.txt` and `app/prj.conf`.

## Acceptance

F01-1 to F01-5 in `docs/requirements.md`. Their tests are in `tests/native_sim/test_fault_injection.py`, and [the development environment](../development.md) says how to run them.
