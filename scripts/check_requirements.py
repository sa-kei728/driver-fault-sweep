"""Checks that requirements, acceptance criteria, and tests belong together.

Run it in any folder: python3 scripts/check_requirements.py
A test names its criteria in a comment: the mark below, then the numbers with commas between them.
It compares the numbers, and not whether a test really checks its criterion.
"""

import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCUMENT = "docs/requirements.md"
MARK = "Covers:"
TEST_FILES = {".py", ".c", ".h", ".cpp", ".sh"}

REQUIREMENT = re.compile(r"REQ-\d{3}")
CRITERION = re.compile(r"F\d{2}-[1-9]\d*")
FEATURE = re.compile(r"F\d{2}")
# Anything that looks like a number of ours, also when it is written wrongly.
MENTION = re.compile(r"(?<![\w-])(?:REQ-\w+|F\d+-\w+)", re.ASCII)

WITHDRAWN = "取り下げ"
PRIORITIES = {"必須", "推奨", WITHDRAWN}
TESTED = "あり"
UNTESTED = "まだ"

REQUIREMENTS = ("要求の一覧", ["ID", "要求", "理由", "優先度", "対応"])
CRITERIA = ("受け入れ条件", ["番号", "条件", "要求", "試作", "テスト"])


@dataclass(frozen=True)
class Requirement:
    id: str
    priority: str
    feature: str


@dataclass(frozen=True)
class Criterion:
    id: str
    requirements: tuple[str, ...]
    test: str


def cells(line: str) -> list[str]:
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip())[1:-1]]


def table(text: str, heading: str, header: list[str]) -> tuple[list[list[str]], list[str]]:
    """The rows of the table in a section, and what is wrong with their form."""
    section = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.DOTALL | re.MULTILINE)
    lines = [cells(line) for line in section[1].splitlines() if line.startswith("|")] if section else []
    if len(lines) < 3 or lines[0] != header:
        return [], [f"{heading}: no table with the columns {', '.join(header)}"]
    rows = lines[2:]
    good = [row for row in rows if len(row) == len(header)]
    return good, [f"{heading}: {row[:1]}: wrong number of columns" for row in rows if len(row) != len(header)]


def read_requirements(text: str) -> tuple[list[Requirement], list[str]]:
    rows, problems = table(text, *REQUIREMENTS)
    found = [Requirement(row[0], row[3], row[4]) for row in rows]
    for item in found:
        if not REQUIREMENT.fullmatch(item.id):
            problems.append(f"{item.id}: not a number of a requirement")
        if item.priority not in PRIORITIES:
            problems.append(f"{item.id}: unknown priority {item.priority}")
        if not FEATURE.fullmatch(item.feature):
            problems.append(f"{item.id}: not a number of a feature: {item.feature}")
    return found, problems


def read_criteria(text: str) -> tuple[list[Criterion], list[str]]:
    rows, problems = table(text, *CRITERIA)
    found = [Criterion(row[0], tuple(row[2].split("、")), row[4]) for row in rows]
    for item in found:
        if not CRITERION.fullmatch(item.id):
            problems.append(f"{item.id}: not a number of an acceptance criterion")
        if item.test not in (TESTED, UNTESTED):
            problems.append(f"{item.id}: the column of the test has to say {TESTED} or {UNTESTED}")
    return found, problems


def check_unique(ids: list[str]) -> list[str]:
    return [f"{name}: {count} rows have this number" for name, count in Counter(ids).items() if count > 1]


def check_criteria(requirements: list[Requirement], criteria: list[Criterion]) -> list[str]:
    """Each requirement has a criterion, and each criterion names requirements that hold."""
    known = {item.id: item for item in requirements}
    problems = []
    for criterion in criteria:
        for name in criterion.requirements:
            if name not in known:
                problems.append(f"{criterion.id}: there is no requirement {name}")
            elif known[name].priority == WITHDRAWN:
                problems.append(f"{criterion.id}: the requirement {name} is withdrawn")
            elif known[name].feature != criterion.id.split("-")[0]:
                problems.append(f"{criterion.id}: the requirement {name} belongs to {known[name].feature}")
    covered = {name for criterion in criteria for name in criterion.requirements}
    problems += [
        f"{item.id}: no acceptance criterion"
        for item in requirements
        if item.priority != WITHDRAWN and item.id not in covered
    ]
    return problems


def check_mentions(text: str, known: set[str]) -> list[str]:
    """The rest of the document names only numbers that exist."""
    return [f"{name}: named in the document, but not defined" for name in sorted(set(MENTION.findall(text)) - known)]


def read_tests(root: Path) -> tuple[dict[str, str], list[str]]:
    """The criteria that the tests name, each with one of its files."""
    found: dict[str, str] = {}
    problems = []
    for path in sorted((root / "tests").rglob("*")):
        if path.suffix not in TEST_FILES:
            continue
        name = path.relative_to(root).as_posix()
        for line in path.read_text(encoding="utf-8").splitlines():
            _, mark, rest = line.partition(MARK)
            numbers = [part.strip() for part in rest.replace("*/", "").split(",")] if mark else []
            wrong = [number for number in numbers if not CRITERION.fullmatch(number)]
            problems += [f"{name}: not a number of an acceptance criterion: {number!r}" for number in wrong]
            found.update({number: name for number in numbers if number not in wrong})
    return found, problems


def check_tests(criteria: list[Criterion], tests: dict[str, str]) -> list[str]:
    known = {item.id for item in criteria}
    problems = [f"{path}: there is no acceptance criterion {name}" for name, path in tests.items() if name not in known]
    for item in criteria:
        if item.test == TESTED and item.id not in tests:
            problems.append(f"{item.id}: no test names it, but the document says {TESTED}")
        if item.test == UNTESTED and item.id in tests:
            problems.append(f"{item.id}: {tests[item.id]} names it, but the document says {UNTESTED}")
    return problems


def check(root: Path) -> list[str]:
    text = (root / DOCUMENT).read_text(encoding="utf-8")
    requirements, problems = read_requirements(text)
    criteria, more = read_criteria(text)
    tests, wrong = read_tests(root)
    ids = [item.id for item in requirements] + [item.id for item in criteria]
    return [
        *problems,
        *more,
        *wrong,
        *check_unique(ids),
        *check_criteria(requirements, criteria),
        *check_mentions(text, set(ids)),
        *check_tests(criteria, tests),
    ]


def main() -> int:
    problems = check(ROOT)
    for problem in problems:
        print(problem)
    print(f"{len(problems)} problems" if problems else "Requirements, criteria, and tests belong together")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
