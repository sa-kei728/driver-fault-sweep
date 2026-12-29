"""Tests of scripts/check_requirements.py: each broken link has to be found.

Run them from the root of the repository: python3 -m unittest discover -s tests
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from check_requirements import DOCUMENT, MARK, check  # noqa: E402

GOOD = """# 要求仕様

## 要求の一覧

| ID | 要求 | 理由 | 優先度 | 対応 |
| --- | --- | --- | --- | --- |
| REQ-001 | a | b | 必須 | F01 |
| REQ-002 | a | b | 推奨 | F01 |
| REQ-003 | a | b | 取り下げ | F02 |

## 受け入れ条件

| 番号 | 条件 | 要求 | 試作 | テスト |
| --- | --- | --- | --- | --- |
| F01-1 | a | REQ-001 | ○ | あり |
| F01-2 | a | REQ-001、REQ-002 |  | まだ |

## 異常な場合の動作

REQ-002とF01-2を参照。
"""
TEST = f"/* {MARK} F01-1 */\n"


class CheckRequirements(unittest.TestCase):
    def problems(self, document: str = GOOD, test: str = TEST) -> list[str]:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, text in ((DOCUMENT, document), ("tests/sweep/main.c", test)):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text, encoding="utf-8")
            return check(root)

    def assert_found(self, problem: str, old: str = "", new: str = "", test: str = TEST) -> None:
        """Changes the good document in one place, and expects exactly this problem."""
        self.assertIn(old, GOOD)
        self.assertEqual([problem], self.problems(GOOD.replace(old, new, 1) if old else GOOD, test))

    def test_good_document(self) -> None:
        self.assertEqual([], self.problems())

    def test_requirement_without_criterion(self) -> None:
        self.assert_found("REQ-002: no acceptance criterion", "REQ-001、REQ-002", "REQ-001")

    def test_criterion_with_unknown_requirement(self) -> None:
        problems = self.problems(GOOD.replace("REQ-001、REQ-002", "REQ-002、REQ-009"))
        self.assertIn("F01-2: there is no requirement REQ-009", problems)

    def test_criterion_without_requirement(self) -> None:
        self.assert_found("F01-1: there is no requirement ", "| REQ-001 | ○", "|  | ○")

    def test_criterion_with_withdrawn_requirement(self) -> None:
        self.assert_found("F01-1: the requirement REQ-003 is withdrawn", "| REQ-001 | ○", "| REQ-001、REQ-003 | ○")

    def test_criterion_of_another_feature(self) -> None:
        self.assert_found("F01-2: the requirement REQ-002 belongs to F02", "推奨 | F01", "推奨 | F02")

    def test_same_number_twice(self) -> None:
        row = "| REQ-002 | a | b | 推奨 | F01 |\n"
        self.assert_found("REQ-002: 2 rows have this number", row, row + row)
        row = "| F01-2 | a | REQ-001、REQ-002 |  | まだ |\n"
        self.assert_found("F01-2: 2 rows have this number", row, row + row)

    def test_wrong_form_of_a_number(self) -> None:
        for old, new, problem in (
            ("| F01-1 |", "| F1-1 |", "F1-1: not a number of an acceptance criterion"),
            ("| REQ-002 |", "| REQ-2 |", "REQ-2: not a number of a requirement"),
            ("必須 | F01", "必須 | F1", "REQ-001: not a number of a feature: F1"),
        ):
            with self.subTest(new):
                self.assertIn(problem, self.problems(GOOD.replace(old, new)))

    def test_unknown_words_in_the_tables(self) -> None:
        self.assert_found("REQ-001: unknown priority 必要", "必須", "必要")
        self.assert_found("F01-2: the column of the test has to say あり or まだ", "まだ", "")

    def test_number_in_the_text_that_is_not_defined(self) -> None:
        self.assert_found("F01-3: named in the document, but not defined", "F01-2を", "F01-3を")

    def test_row_with_a_missing_column(self) -> None:
        problems = self.problems(GOOD.replace("| REQ-001 | a | b |", "| REQ-001 | a |"))
        self.assertIn("要求の一覧: ['REQ-001']: wrong number of columns", problems)

    def test_table_that_cannot_be_read(self) -> None:
        for old in ("## 要求の一覧", "## 受け入れ条件", "| ID |", "| 番号 |"):
            with self.subTest(old):
                self.assertTrue(any("no table with the columns" in p for p in self.problems(GOOD.replace(old, "x"))))

    def test_test_with_unknown_criterion(self) -> None:
        test = f"# {MARK} F01-1, F09-1\n"
        self.assert_found("tests/sweep/main.c: there is no acceptance criterion F09-1", test=test)

    def test_test_with_wrong_form(self) -> None:
        test = f"# {MARK} F01-1 F01-2\n{TEST}"
        self.assert_found("tests/sweep/main.c: not a number of an acceptance criterion: 'F01-1 F01-2'", test=test)

    def test_criterion_whose_test_is_gone(self) -> None:
        self.assert_found("F01-1: no test names it, but the document says あり", test="/* F01-1 */\n")

    def test_criterion_whose_test_is_not_in_the_document(self) -> None:
        test = f"# {MARK} F01-1, F01-2\n"
        self.assert_found("F01-2: tests/sweep/main.c names it, but the document says まだ", test=test)


if __name__ == "__main__":
    unittest.main()
