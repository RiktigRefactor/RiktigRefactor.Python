"""docs/hazards.md and docs/extract-method.md answer every hazard for every refactoring that is not experimental, with test cases that exist."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from riktigrefactor.refactorings import REFACTORINGS

REPOSITORY = Path(__file__).parent.parent
HAZARDS = [f"H-{number}" for number in range(1, 21)]
COLUMNS = ["rename", "extract-iife", "move-static-member"]
# Extract Method answers the hazards in a table of its own, under its "Hazards" heading.
SEPARATE_TABLES = ["extract-method"]
# Headings that are not their refactoring's name with spaces for hyphens.
NAMES = {"Extract Non-capturing Lambda / IIFE": "extract-iife"}
ANSWER = re.compile(r"(Cannot arise|Refused|Preserved|Limitation)\b")
LINK = re.compile(r"\]\(([^)\s]+)\)")


def table_rows(text: str) -> list[list[str]]:
    rows = [
        line.strip().strip("|").split(" | ")
        for line in text.splitlines()
        if line.startswith("|")
    ]
    return [
        [cell.strip() for cell in row] for row in rows if not set(row[0]) <= set("-|")
    ]


def problems_in(text: str, expected_columns: list[str] = COLUMNS) -> list[str]:
    header, *rows = table_rows(text)
    columns = [NAMES.get(name, name.lower().replace(" ", "-")) for name in header[1:]]
    if columns != expected_columns:
        return [f"the columns are {columns}"]
    return problems_in_rows(rows, expected_columns)


def problems_in_rows(rows: list[list[str]], columns: list[str]) -> list[str]:
    answers = {re.match(r"\[(H-\d+)\]", row[0]).group(1): row[1:] for row in rows}
    problems = [f"{hazard} has no row" for hazard in HAZARDS if hazard not in answers]
    for hazard, cells in answers.items():
        if len(cells) != len(columns):
            problems.append(f"{hazard} has {len(cells)} answers")
        for refactoring, cell in zip(columns, cells):
            problems.extend(
                f"{hazard}, {refactoring}: {problem}"
                for problem in problems_in_answer(refactoring, cell)
            )
    return problems


def problems_in_answer(refactoring: str, cell: str) -> list[str]:
    answer = ANSWER.match(cell)
    if answer is None:
        return ["no answer"]
    links = LINK.findall(cell)
    cases = [link[len("../") :] for link in links if link.startswith("../tests/cases/")]
    problems = [
        f"{case} does not exist"
        for case in cases
        if not (REPOSITORY / case / "case.json").is_file()
    ]
    if answer.group(1) in ("Refused", "Preserved") and not any(
        c.startswith(f"tests/cases/{refactoring}/") for c in cases
    ):
        problems.append("no test case")
    if answer.group(1) == "Limitation" and not any(
        link.startswith("limitations.md#") for link in links
    ):
        problems.append("no link to a limitation")
    headings = re.findall(
        r"^#+ (.*)$",
        (REPOSITORY / "docs/limitations.md").read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    anchors = {
        re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
        for heading in headings
    }
    problems += [
        f"{link} has no such heading"
        for link in links
        if link.startswith("limitations.md#") and link[15:] not in anchors
    ]
    return problems


def document() -> str:
    text = (REPOSITORY / "docs/hazards.md").read_text(encoding="utf-8")
    return text.partition("## Adversarial passes")[0]


def extract_method_document() -> str:
    text = (REPOSITORY / "docs/extract-method.md").read_text(encoding="utf-8")
    return text.partition("\n## Hazards\n")[2].partition("\n## ")[0]


def test_every_hazard_is_answered():
    assert problems_in(document()) == []


def test_every_hazard_is_answered_for_extract_method():
    assert problems_in(extract_method_document(), ["extract-method"]) == []


def test_the_columns_and_tables_are_the_refactorings_that_are_not_experimental():
    assert sorted(COLUMNS + SEPARATE_TABLES) == sorted(
        r.name for r in REFACTORINGS if not r.is_experimental
    )


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (lambda text: re.sub(r"\n\| \[H-7\].*", "", text), "H-7 has no row"),
        (
            lambda text: text.replace(" | Move Static Member |", " |"),
            "the columns are ['rename', 'extract-iife']",
        ),
        (
            lambda text: text.replace("names/dunder-name/", "names/no-such-case/"),
            "H-4, rename: tests/cases/rename/names/no-such-case/ does not exist",
        ),
        (
            lambda text: text.replace(
                "Cannot arise: no value is copied.", "Never seen."
            ),
            "H-11, rename: no answer",
        ),
    ],
)
def test_a_gap_in_the_table_is_found(change, problem):
    assert change(document()) != document()
    assert problem in problems_in(change(document()))


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (lambda text: re.sub(r"\n\| \[H-7\].*", "", text), "H-7 has no row"),
        (
            lambda text: text.replace(
                "Cannot arise: Python has no arithmetic context",
                "Never seen: Python has no arithmetic context",
            ),
            "H-10, extract-method: no answer",
        ),
        (
            lambda text: text.replace(
                "refusals/name-is-a-global/", "refusals/no-such-case/"
            ),
            "H-1, extract-method: tests/cases/extract-method/refusals/no-such-case/ does not exist",
        ),
        (
            lambda text: text.replace("(limitations.md#", "(limitations-gone.md#"),
            "H-9, extract-method: no link to a limitation",
        ),
    ],
)
def test_a_gap_in_the_table_of_extract_method_is_found(change, problem):
    assert change(extract_method_document()) != extract_method_document()
    assert problem in problems_in(change(extract_method_document()), ["extract-method"])
