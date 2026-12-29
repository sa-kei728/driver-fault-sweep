# F05: List the Devices

[日本語](../ja/specs/F05-devices.md)

## Why

An address that somebody copies by hand can be wrong, and a device that was never tried can look as if it had passed. This feature reads the devices from the devicetree of the build, and says which of them have no scenario.

It fulfils REQ-031 to REQ-033 in `docs/requirements.md`.

## Behavior

[The interface of the command](../interfaces/command.md) describes the table and the JSON file. In addition:

- A device is listed when it is enabled and connected to an enabled controller with `zephyr,i2c-emul-controller`. Whether it has an emulator is not checked.
- The devicetree is `zephyr.dts`, next to the program. The file `CMakeCache.txt` of the build names the Zephyr that it was built with, and the module `dtlib` of that Zephyr reads the devicetree. Nothing has to be installed.
- A device without a scenario is not supported. It does not change the exit code, because whoever uses the tool cannot do anything about it.
- The command ends with 2, gives the reason, and tries nothing when the devicetree cannot be read, when no device has a scenario, or when a scenario uses a device that the devicetree does not have. In the last case, the program and the devicetree do not come from the same build.

## Parts

| Part | Knows about the device |
|---|---|
| `driver_fault_sweep/devices.py`: reads the devicetree. The only part that knows how Zephyr stores it | No |
| `driver_fault_sweep/report.py`: shows the devices | No |

## Acceptance

F05-1 to F05-3 in `docs/requirements.md`. Their tests are in `tests/native_sim/test_command.py` and `tests/test_devices.py`, and [the development environment](../development.md) says how to run them. The device without a scenario comes from `tests/native_sim/more_devices.overlay`.
