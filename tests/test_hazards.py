"""docs/hazards.md answers every hazard for every refactoring that is not experimental, with test cases that exist."""

import re
from pathlib import Path

import pytest

from riktigrefactor.refactorings import REFACTORINGS

REPOSITORY = Path(__file__).parent.parent
HAZARDS = [f"H-{number}" for number in range(1, 21)]
COLUMNS = ["rename", "extract-iife", "move-static-member"]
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


def problems_in(text: str) -> list[str]:
    header, *rows = table_rows(text.partition("## Adversarial passes")[0])
    columns = [NAMES.get(name, name.lower().replace(" ", "-")) for name in header[1:]]
    if columns != COLUMNS:
        return [f"the columns are {columns}"]
    answers = {re.match(r"\[(H-\d+)\]", row[0]).group(1): row[1:] for row in rows}
    problems = [f"{hazard} has no row" for hazard in HAZARDS if hazard not in answers]
    for hazard, cells in answers.items():
        if len(cells) != len(COLUMNS):
            problems.append(f"{hazard} has {len(cells)} answers")
        for refactoring, cell in zip(COLUMNS, cells, strict=False):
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
    cases = [
        link.removeprefix("../") for link in links if link.startswith("../tests/cases/")
    ]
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
    return (REPOSITORY / "docs/hazards.md").read_text(encoding="utf-8")


def test_every_hazard_is_answered():
    assert problems_in(document()) == []


def test_the_columns_are_the_refactorings_that_are_not_experimental():
    assert sorted(COLUMNS) == sorted(
        r.name for r in REFACTORINGS if not r.is_experimental
    )


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (lambda text: re.sub(r"\n\| \[H-7\].*", "", text), "H-7 has no row"),
        (
            lambda text: text.replace(" | Move static member |", " |"),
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
