"""Tests the emulator that comes from the definition of the P3T1755."""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import programs

from driver_fault_sweep import part, program
from driver_fault_sweep.judgement import judge
from driver_fault_sweep.normal import try_values
from driver_fault_sweep.sweep import sweep

DEFINITION = program.SOURCE / "parts" / "p3t1755.yaml"
PASSED = re.compile(r"^ PASS - (test_\w+)", re.MULTILINE)
# The handwritten tests of Zephyr, and the ones in part_emulator/src.
HANDWRITTEN, OWN = 11, 15


class SameResultsTest(unittest.TestCase):
    """Compares the judgements with those of the handwritten emulator of Zephyr.

    The registers of the handwritten one are all 0 after a reset, unlike those of the part, so the runs differ.
    """

    def setUp(self) -> None:
        self.made = programs.program()
        self.handwritten = programs.program(programs.HANDWRITTEN)
        self.listing = program.listing(self.made)
        self.assertEqual(self.listing, program.listing(self.handwritten))

    # Covers: F08-1
    def test_the_sweep_is_the_same(self) -> None:
        scenarios = [each for each in self.listing.scenarios if each.device.startswith("p3t1755")]
        self.assertEqual(["SC-1", "SC-2", "SC-3", "SC-4"], [each.name for each in scenarios])
        made, handwritten = (
            [
                (judged.pair.scenario, judged.pair.number, judged.judgements)
                for judged in judge(scenarios, sweep(each, scenarios))
            ]
            for each in (self.made, self.handwritten)
        )
        self.assertEqual(5, len(made))
        self.assertEqual(handwritten, made)

    # Covers: F08-1
    def test_the_values_are_the_same(self) -> None:
        (check,) = (each for each in self.listing.normal_checks if each.name == "NC-1")
        results = try_values(self.made, [check])
        self.assertEqual(try_values(self.handwritten, [check]), results)


class EmulatorTest(unittest.TestCase):
    # Covers: F08-10
    def test_the_tests_in_c_pass(self) -> None:
        """This runs the handwritten tests of Zephyr with the emulator from the definition, and its own tests."""
        command = [str(programs.program(programs.PART_EMULATOR))]
        run = subprocess.run(command, capture_output=True, text=True, timeout=program.TIME_LIMIT, check=False)
        self.assertEqual(0, run.returncode, run.stdout)
        self.assertEqual(HANDWRITTEN + OWN, len(set(PASSED.findall(run.stdout))), run.stdout)


class DefinitionTest(unittest.TestCase):
    """Runs the generator as the build does, with the Python of Zephyr."""

    def refused(self, text: str) -> str:
        """What the generator says about the definition. It must not write anything."""
        with tempfile.TemporaryDirectory() as name:
            source, folder = Path(name) / "p3t1755.yaml", Path(name) / "made"
            source.write_text(text, encoding="utf-8")
            command = ["python3", str(part.__file__), str(source), str(folder)]
            run = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(1, run.returncode, run.stderr)
            self.assertFalse(folder.exists())
        return run.stderr

    # Covers: F08-2
    def test_a_missing_origin(self) -> None:
        text = DEFINITION.read_text(encoding="utf-8")
        origin = re.compile(r"^  (\w+): (\{.*), from: [^}]*\}$", re.MULTILINE)
        found = list(origin.finditer(text))
        self.assertEqual(11, len(found))
        for match in found:
            with self.subTest(match[1]):
                shorter = f"{text[: match.start()]}  {match[1]}: {match[2]}}}{text[match.end() :]}"
                self.assertRegex(self.refused(shorter), rf"\.{match[1]}\.from: missing")
        self.assertIn("source: missing", self.refused(re.sub("(?m)^source: .*\n", "", text)))

    # Covers: F08-3
    def test_an_unknown_item(self) -> None:
        text = DEFINITION.read_text(encoding="utf-8")
        self.assertIn("registers.temp.adr: unknown item", self.refused(text.replace("addr: 0x00", "adr: 0x00")))
        self.assertIn("timing: unknown item", self.refused(text + "timing: {}\n"))

    # Covers: F08-3
    def test_a_register_that_is_not_there(self) -> None:
        text = DEFINITION.read_text(encoding="utf-8")
        said = self.refused(text.replace("sd: {reg: conf", "sd: {reg: config"))
        self.assertIn("fields.sd.reg: there is no register config", said)

    def test_a_name_that_is_there_twice(self) -> None:
        text = DEFINITION.read_text(encoding="utf-8")
        said = self.refused(text.replace("  tlow:", "  temp:"))
        self.assertIn("registers.temp: more than once", said)

    def test_a_text_that_is_not_yaml(self) -> None:
        self.assertIn("not YAML", self.refused("registers: {"))


if __name__ == "__main__":
    unittest.main()
