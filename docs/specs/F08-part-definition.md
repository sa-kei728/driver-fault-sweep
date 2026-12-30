# F08: Make the Emulator from a Definition

[日本語](../ja/specs/F08-part-definition.md)

## Why

The handwritten emulator of the P3T1755 gives a new temperature at once. A driver that reads before the conversion is over passes with it, and fails with the real part. This feature makes an emulator that needs as long as the data sheet says, from a short definition instead of a program in C for each part.

It fulfils REQ-055 to REQ-065 in `docs/requirements.md`.

## Behavior

[The interface of the definition](../interfaces/part-definition.md) describes the format, the behavior of the emulator, and what happens with mistakes. In addition:

- The tool always uses the emulator made from the definition for the P3T1755. The handwritten one of Zephyr is only there for a test that compares the judgements. The CMake option `HANDWRITTEN_P3T1755` chooses it.
- The emulators of the other parts stay as they are.
- The build makes the emulator. When the definition changes, the next build makes it again.
- The time in the simulation has steps of 0.1 ms (`app/clock.conf`). With the 10 ms that `native_sim` has by itself, a wait of 5 ms would take longer than the conversion.
- No timer runs in the emulator. Whoever reads or changes the registers first brings them to the present, so that the count of transfers and the order of events stay the same in each run.
- The step and the range of the temperature, which the scenarios need, also come from the definition.

## Parts

| Part | Knows about the device |
|---|---|
| `app/parts/p3t1755.yaml`: the definition | Yes |
| `driver_fault_sweep/part.py`: checks a definition, and makes a table in C from it | No |
| `app/part_emul.cmake`: runs it in the build | No |
| `app/src/part_emul.c`: the emulator, which works with the table of any part | No |
| `app/src/p3t1755_part_emul.c`: offers the functions of the handwritten emulator, so that the tests of Zephyr and the scenarios work with either | Yes |

## Acceptance

F08-1 to F08-10 in `docs/requirements.md`. Their tests are in `tests/native_sim/test_part_emulator.py` and `tests/native_sim/part_emulator/`, and [the development environment](../development.md) says how to run them. The second one builds the handwritten tests of Zephyr, without a change, together with the emulator made from the definition. `tests/test_part.py` tests the check of a definition without Zephyr.
