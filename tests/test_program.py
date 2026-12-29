"""Tests how the output of the program is read, and that its document names what the code has."""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from driver_fault_sweep.program import Ending, ProgramError, Run, Snapshot, Transfer, Unfinished, parse

PREPARED = '@ {"event":"prepared","value_micro":20000000,"state":1}\n'
TRANSFER = '@ {"event":"transfer","number":1,"address":73,"direction":"read","first_byte":-1,"length":2,"result":-5}\n'
OPERATED = '@ {"event":"operated","result":-5,"value_micro":20000000,"state":1}\n'
DOCUMENTS = ["docs/interfaces/program.md", "docs/ja/interfaces/program.md"]


class Parse(unittest.TestCase):
    def test_reads_a_run_between_other_lines(self) -> None:
        same = Snapshot(20_000_000, 1)
        run = Run(same, (Transfer(1, 73, "read", None, 2, -5),), -5, same)
        self.assertEqual(parse(f"a message\n{PREPARED}{TRANSFER}another\n{OPERATED}"), run)

    def test_refuses_a_run_that_is_not_whole(self) -> None:
        for output in ("", PREPARED, PREPARED + TRANSFER, TRANSFER + OPERATED, PREPARED + OPERATED + TRANSFER):
            with self.subTest(output=output), self.assertRaises(ProgramError):
                parse(output)


class Stopped(unittest.TestCase):
    def test_keeps_the_transfers_that_were_over(self) -> None:
        stop = Unfinished(Ending.KILLED, "too slow", PREPARED + TRANSFER + TRANSFER[:30])
        self.assertEqual(stop.transfers, (Transfer(1, 73, "read", None, 2, -5),))
        self.assertTrue(str(stop).startswith("too slow\n"))


class Document(unittest.TestCase):
    """The first column of each table names an option, an event, or a field."""

    def test_names_the_same_as_the_code(self) -> None:
        main = (ROOT / "app/src/main.c").read_text(encoding="utf-8")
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
