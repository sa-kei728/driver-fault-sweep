"""Tests the check of the definition of a part, without a build and without PyYAML."""

import copy
import unittest
from typing import Any

from driver_fault_sweep import part

ORIGIN = {"from": "Table 1"}
GOOD: dict[str, Any] = {
    "part": "maker,part-1",
    "source": "Maker, Rev. 1",
    "registers": {
        "value": {"addr": 0, "bytes": 2, "access": "ro", "reset": 0, **ORIGIN},
        "conf": {"addr": 1, "bytes": 1, "access": "rw", "reset": 0x28, **ORIGIN},
    },
    "fields": {"go": {"reg": "conf", "bit": 7, "reads": 0, **ORIGIN}, "off": {"reg": "conf", "bit": 0, **ORIGIN}},
    "channels": {"heat": {"reg": "value", "pos": 4, "bits": 12, "signed": True, "lsb": 0.0625, **ORIGIN}},
    "behavior": {
        "continuous": {"when": {"off": 0}, "update": "heat", **ORIGIN},
        "one_shot": {"when": {"off": 1}, "start": {"go": 1}, "after_us": 12000, "update": "heat", **ORIGIN},
    },
}


def changed(place: str, value: Any) -> dict[str, Any]:
    """The good definition with another value in one place, such as fields.go.bit."""
    definition = copy.deepcopy(GOOD)
    *path, last = place.split(".")
    entry = definition
    for name in path:
        entry = entry[name]
    entry[last] = value
    return definition


class CheckTest(unittest.TestCase):
    def problems(self, definition: Any) -> list[str]:
        with self.assertRaises(part.DefinitionError) as raised:
            part.check(definition)
        return raised.exception.problems

    def test_a_good_definition(self) -> None:
        part.check(GOOD)

    def test_a_value_that_does_not_fit(self) -> None:
        wrong = {
            "part": "p3t1755",
            "source": " ",
            "registers.conf.addr": 256,
            "registers.conf.bytes": True,
            "registers.conf.access": "wo",
            "registers.conf.reset": "0x28",
            "fields.go.bit": 16,
            "fields.go.bits": 0,
            "fields.go.reads": 1,
            "channels.heat.signed": 1,
            "channels.heat.lsb": 0.0000001,
            "behavior.one_shot.after_us": 0,
            "behavior.one_shot.start": {"go": 1, "off": 1},
        }
        for place, value in wrong.items():
            with self.subTest(place):
                (problem,) = self.problems(changed(place, value))
                self.assertTrue(problem.startswith(f"{place}: "), problem)

    def test_a_reference_that_does_not_fit(self) -> None:
        wrong = {
            "registers.conf.addr": (0, "registers.conf.addr"),
            "registers.conf.reset": (0x100, "registers.conf.reset"),
            "fields.go.bit": (8, "fields.go"),
            "fields.go.bits": (2, "fields.go"),
            "fields.off.bits": (2, "behavior.continuous.when"),
            "channels.heat.pos": (5, "channels.heat"),
            "channels.heat.reg": ("other", "channels.heat.reg"),
            "behavior.continuous.when": ({"on": 1}, "behavior.continuous.when"),
            "behavior.continuous.update": ("cold", "behavior.continuous.update"),
        }
        for place, (value, named) in wrong.items():
            with self.subTest(place):
                self.assertTrue(self.problems(changed(place, value))[0].startswith(f"{named}: "))

    def test_conditions_in_two_registers(self) -> None:
        (problem,) = self.problems(changed("fields.go", {"reg": "value", "bit": 0, **ORIGIN}))
        self.assertIn("conf, value", problem)

    def test_every_mistake_is_there(self) -> None:
        definition = changed("registers.conf.adr", 1)
        del definition["registers"]["conf"]["addr"]
        definition["behavior"].pop("continuous")
        self.assertEqual(
            ["registers.conf.adr: unknown item", "registers.conf.addr: missing", "behavior.continuous: missing"],
            [problem.partition(". ")[0] for problem in self.problems(definition)],
        )

    def test_what_is_not_a_definition(self) -> None:
        wrong: list[Any] = [None, [], "text", {}, changed("registers", {}), changed("fields.go", None)]
        for definition in wrong:
            with self.subTest(definition):
                self.assertTrue(self.problems(definition))

    def test_more_registers_than_the_emulator_has_room_for(self) -> None:
        register = GOOD["registers"]["conf"]
        many = {f"r{number}": {**register, "addr": number} for number in range(2, part.MAX_REGISTERS + 1)}
        definition = changed("registers", {**GOOD["registers"], **many})
        self.assertIn(f"{part.MAX_REGISTERS + 1} registers", self.problems(definition)[0])


class TableTest(unittest.TestCase):
    def test_the_numbers_of_the_definition(self) -> None:
        text = part.table(GOOD, "part.yaml")
        for line in (
            "#define DT_DRV_COMPAT maker_part_1",
            "{.address = 0x01, .bytes = 1, .writable = true, .reset = 0x0028, .reads_zero = 0x0080},",
            ".value_register = 0,",
            ".mode_register = 1,",
            ".continuous = {.mask = 0x0001, .value = 0x0000},",
            ".start = {.mask = 0x0080, .value = 0x0080},",
            ".conversion_us = 12000,",
        ):
            self.assertIn(line, text)

    def test_bits_that_read_as_zero(self) -> None:
        low = {"reg": "conf", "bit": 1, "bits": 4, "reads": 0, **ORIGIN}
        self.assertIn(".reads_zero = 0x009e}", part.table(changed("fields.low", low), "part.yaml"))

    def test_the_range_of_a_channel(self) -> None:
        signed = part.constants(GOOD, "part.yaml")
        self.assertIn("#define PART_1_HEAT_STEP_MICRO 62500\n", signed)
        self.assertIn("#define PART_1_HEAT_MIN (-2048)\n#define PART_1_HEAT_MAX 2047\n", signed)
        unsigned = part.constants(changed("channels.heat.signed", False), "part.yaml")
        self.assertIn("#define PART_1_HEAT_MIN (0)\n#define PART_1_HEAT_MAX 4095\n", unsigned)


if __name__ == "__main__":
    unittest.main()
