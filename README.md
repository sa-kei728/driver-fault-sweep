# driver-fault-sweep

[日本語](README.ja.md)

> Fails the bus transfers of a Zephyr device driver one at a time, and judges how the driver reacts, for people who write drivers without a board at hand.

## Overview

Drivers are hard to test for a failed transfer: a real board rarely fails at the moment you want, and handwritten tests miss places. This tool counts the transfers of an operation, fails each one in turn, and judges three things:

1. **Error:** the operation that failed returned an error.
2. **Recovery:** the next normal read returns the right value.
3. **Time:** the operation ended within a set time.

**Status:** the requirements are written, and the tool does not exist yet. The first version (v0.1) covers the unmodified P3T1755 temperature sensor driver on I2C, with Zephyr v4.5.1.

## Getting Started

### Prerequisites

- Ubuntu 24.04 and Zephyr v4.5.1. No board is needed. For general development tools, see [docs/tools.md](docs/tools.md).

### Setup

The tool itself does not run yet. To prepare Zephyr and run its handwritten tests, see [docs/development.md](docs/development.md).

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
- [Development environment](docs/development.md)
- [Development tools](docs/tools.md)
- [Agent harness](docs/harness.md)
- [Rules of development and maintenance](docs/rules.md)
- [Security policy](SECURITY.md)

## License

[Apache License 2.0](LICENSE)
