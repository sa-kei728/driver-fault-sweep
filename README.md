# driver-fault-sweep

[日本語](README.ja.md)

> Fails the bus transfers of a Zephyr device driver one at a time, and judges how the driver reacts, for people who write drivers without a board at hand.

## Overview

Drivers are hard to test for a failed transfer: a real board rarely fails at the moment you want, and handwritten tests miss places. This tool counts the transfers of an operation, fails each one in turn, and judges four things:

1. **Error:** the operation that failed returned an error.
2. **Recovery:** the next normal read returns the right value.
3. **Time:** the operation ended within a set time.
4. **Remaining value:** right after the operation, the driver gives the old value or the new one, and not a mixture.

**Status:** the first version is v0.1. Its [release](https://github.com/sa-kei728/driver-fault-sweep/releases) says what it does and what its limits are. One command builds a program with the driver, and shows the results. It can fail each transfer of an operation in turn, judge the first three points, leave out what the driver does on purpose, and list the devices. The first version covers the unmodified P3T1755 temperature sensor driver on I2C, with Zephyr v4.5.1. `main` is on the way to v0.2: it also covers the ADT7420, the SB-TSI, the memory of the clock MCP7940N, and the EEPROM AT24, judges the remaining value, tries some values without a fault, and tries each driver in two builds, so that a variable that was never set does not look right by chance.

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
- [Interface of the command](docs/interfaces/command.md)
- [Interface of the program on native_sim](docs/interfaces/program.md)
- [Development environment](docs/development.md)
- [Development tools](docs/tools.md)
- [Agent harness](docs/harness.md)
- [Rules of development and maintenance](docs/rules.md)
- [Security policy](SECURITY.md)

## License

[Apache License 2.0](LICENSE)
