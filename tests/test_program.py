"""Tests how the output of the program is read, and that its document names what the code has."""

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from driver_fault_sweep.program import (
    Area,
    Checked,
    Content,
    Conversion,
    Ending,
    Operated,
    ProgramError,
    Reading,
    Retried,
    Run,
    Snapshot,
    Transfer,
    Unfinished,
    ValueRun,
    in_ms,
    in_units,
    parse,
    parse_value,
)

PREPARED = (
    '@ {"event":"prepared","value_micro":20000000,"data":"","conversion":null,"state":[{"address":1,"bytes":"1b"}]}\n'
)
TRANSFER = '@ {"event":"transfer","number":1,"address":73,"direction":"read","first_byte":-1,"length":2,"result":-5}\n'
OPERATED = (
    '@ {"event":"operated","result":-5,"duration_ms":30,"value_micro":20000000,"data":"","conversion":null,'
    '"state":[{"address":1,"bytes":"1b"}]}\n'
)
RETRIED = '@ {"event":"retried","result":0,"state":[]}\n'
CHECKED = '@ {"event":"checked","result":0,"value_micro":40000000,"data":"","conversion":null,"state":[]}\n'
STATE = (Area(1, "1b"),)
DOCUMENTS = ["docs/interfaces/program.md", "docs/ja/interfaces/program.md"]


class Parse(unittest.TestCase):
    def test_reads_a_run_between_other_lines(self) -> None:
        same = Snapshot(20_000_000, STATE)
        failed = (Transfer(1, 73, "read", None, 2, -5),)
        run = Run(same, failed, Operated(-5, 30, same), Retried(0, ()), Checked(0, Snapshot(40_000_000)))
        self.assertEqual(parse(f"a message\n{PREPARED}{TRANSFER}another\n{OPERATED}{RETRIED}{CHECKED}"), run)

    def test_reads_what_was_over_when_a_run_ended_early(self) -> None:
        same = Snapshot(20_000_000, STATE)
        self.assertEqual(parse(""), Run())
        self.assertEqual(parse(PREPARED), Run(same))
        self.assertEqual(parse(PREPARED + OPERATED), Run(same, operated=Operated(-5, 30, same)))

    def test_leaves_out_the_place_that_zephyr_names_in_a_panic(self) -> None:
        self.assertEqual(parse(f"{PREPARED}@ drivers/sensor/p3t1755.c:106\n"), Run(Snapshot(20_000_000, STATE)))

    def test_refuses_events_in_a_wrong_order(self) -> None:
        for output in (TRANSFER + OPERATED, PREPARED + OPERATED + TRANSFER, PREPARED + CHECKED, OPERATED + OPERATED):
            with self.subTest(output=output), self.assertRaises(ProgramError):
                parse(output)

    def test_reads_the_bytes_of_a_memory(self) -> None:
        was_set = '@ {"event":"value_set","value_micro":null,"before_micro":null,"data":"0aff"}\n'
        read = '@ {"event":"value_read","result":0,"value_micro":null,"data":"0aff","conversion":null}\n'
        self.assertEqual(parse_value(was_set + read), ValueRun(Content(None, "0aff"), Reading(0, None, "0aff")))

    def test_reads_how_far_a_conversion_was(self) -> None:
        was_set = '@ {"event":"value_set","value_micro":7,"before_micro":4,"data":""}\n'
        for state, after_us in (("none", None), ("running", 5_100), ("stopped", 5_100), ("finished", 12_000)):
            shown = json.dumps({"state": state, "after_us": after_us, "needs_us": 12_000})
            read = f'@ {{"event":"value_read","result":0,"value_micro":4,"data":"","conversion":{shown}}}\n'
            with self.subTest(state=state):
                reading = Reading(0, 4, "", Conversion(state, after_us, 12_000))
                self.assertEqual(parse_value(was_set + read), ValueRun(Content(7, "", 4), reading))

    def test_does_not_mix_a_scenario_and_a_value(self) -> None:
        value_set = '@ {"event":"value_set","value_micro":7,"before_micro":null,"data":""}\n'
        with self.assertRaises(ProgramError):
            parse(value_set)
        with self.assertRaises(ProgramError):
            parse_value(value_set + OPERATED)

    def test_shows_millionths_as_people_write_them(self) -> None:
        shown = [in_units(micro) for micro in (-128_000_000, -10_500_000, 0, 127_937_500, 1)]
        self.assertEqual(shown, ["-128", "-10.5", "0", "127.9375", "0.000001"])

    def test_shows_microseconds_as_milliseconds(self) -> None:
        self.assertEqual([in_ms(us) for us in (0, 5_100, 12_000, 12_001)], ["0", "5.1", "12", "12.001"])


class Stopped(unittest.TestCase):
    def test_keeps_the_transfers_that_were_over(self) -> None:
        stop = Unfinished(Ending.KILLED, "too slow", PREPARED + TRANSFER + TRANSFER[:30])
        self.assertEqual(parse(stop.output).transfers, (Transfer(1, 73, "read", None, 2, -5),))
        self.assertTrue(str(stop).startswith("too slow\n"))


class Document(unittest.TestCase):
    """The first column of each table names an option, an event, or a field."""

    def test_names_the_same_as_the_code(self) -> None:
        main = "".join((ROOT / f"app/src/{name}.c").read_text(encoding="utf-8") for name in ("main", "output"))
        options = {f"--{name}" for name in re.findall(r'\.option = "(\w+)"', main)}
        events = set(re.findall(r'\\"event\\":\\"(\w+)\\"', main))
        fields = set(re.findall(r'\\"(\w+)\\":', main)) - {"event"}
        self.assertTrue(options and events and fields)
        for document in DOCUMENTS:
            text = (ROOT / document).read_text(encoding="utf-8")
            named = set(re.findall(r"^\| `([\w-]+)", text, re.MULTILINE))
            with self.subTest(document=document):
                self.assertEqual(named, options | events | fields)


if __name__ == "__main__":
    unittest.main()
