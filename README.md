# driver-fault-sweep

[日本語](README.ja.md)

> Fails the bus transfers of a Zephyr device driver one at a time, and judges how the driver reacts, for people who write drivers without a board at hand.

## Overview

Drivers are hard to test for a failed transfer: a real board rarely fails at the moment you want, and handwritten tests miss places. This tool counts the transfers of an operation, fails each one in turn, and judges four things:

1. **Error:** the operation that failed returned an error.
2. **Recovery:** the next normal read returns the right value.
3. **Time:** the operation ended within a set time.
4. **Remaining value:** right after the operation, the driver gives the old value or the new one, and not a mixture.

**Status:** this is v0.3. The [releases](https://github.com/sa-kei728/driver-fault-sweep/releases) say what each version does and what its limits are. One command builds a program with the drivers, and shows the results. It fails each transfer of an operation in turn, judges the four points, tries some values without a fault, leaves out what a driver does on purpose, and lists the devices. It covers the unmodified I2C drivers of Zephyr v4.5.1 for five parts: the temperature sensors P3T1755, ADT7420, and SB-TSI, the memory of the clock MCP7940N, and the EEPROM AT24. It tries each driver in two builds, so that a variable that was never set does not look right by chance. For the P3T1755, it makes the emulator from [a definition of the part](docs/interfaces/part-definition.md), and also fails a driver that does not wait until a measurement is done.

## Getting Started

### Prerequisites

- Ubuntu 24.04 and Zephyr v4.5.1. No board is needed. For general development tools, see [docs/tools.md](docs/tools.md).

### Setup

Prepare Zephyr once, as [docs/development.md](docs/development.md) says.

### Try the driver

```sh
python3 scripts/zephyr.py sweep
```

The options, the table, and the exit codes are in [docs/interfaces/command.md](docs/interfaces/command.md).

## Development

```sh
python3 scripts/check_docs.py
python3 scripts/check_requirements.py
python3 -m unittest discover -s tests
```

Instructions for coding agents are in [AGENTS.md](AGENTS.md).

## Documentation

- [Proposal](docs/proposal.md) (Japanese only)
- [Requirements](docs/requirements.md) (Japanese only)
- [Interfaces that the tool may cover](docs/target-interfaces.md) (Japanese only)
- [Specification: fail one transfer and record the transfers](docs/specs/F01-fault-injection.md)
- [Specification: fail each transfer in turn](docs/specs/F02-sweep.md)
- [Specification: judge the driver](docs/specs/F03-judgement.md)
- [Specification: show the results](docs/specs/F04-report.md)
- [Specification: list the devices](docs/specs/F05-devices.md)
- [Specification: run it with one command](docs/specs/F06-one-command.md)
- [Specification: make the emulator from a definition](docs/specs/F08-part-definition.md)
- [Interface of the command](docs/interfaces/command.md)
- [Interface of the program on native_sim](docs/interfaces/program.md)
- [Interface of the definition of a part](docs/interfaces/part-definition.md)
- [Development environment](docs/development.md)
- [Development tools](docs/tools.md)
- [Agent harness](docs/harness.md)
- [Rules of development and maintenance](docs/rules.md)
- [Security policy](SECURITY.md)

## License

[Apache License 2.0](LICENSE)
