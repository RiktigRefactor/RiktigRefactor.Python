"""The lists of refactorings in the documentation agree with riktigrefactor.refactorings.

The status table of README.md is generated. Run with RIKTIG_WRITE_EXPECTED=1 to write its include file, and then
`mise run mdsnippets` to copy that into README.md.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from riktigrefactor.commit_message import title_of
from riktigrefactor.refactoring_descriptor import RefactoringDescriptor
from riktigrefactor.refactorings import REFACTORINGS

REPOSITORY = Path(__file__).resolve().parents[1]
STATUS_TABLE = REPOSITORY / "docs/refactoring-status.include.md"

TITLES_THAT_DIFFER_FROM_COMMIT_MESSAGES = {
    "extract-iife": "Extract Non-capturing Lambda / IIFE",
    "replace-duplicate-function": "Replace Duplicate Method (Python: function)",
    "collapse-else-if": "Collapse Else-If",
    "expand-else-if": "Expand Else-If",
}
SHARED_DOCUMENTATION_PAGES = {"remove-comment": "change-comment"}


def status_row(refactoring: RefactoringDescriptor) -> str:
    name = refactoring.name
    title = TITLES_THAT_DIFFER_FROM_COMMIT_MESSAGES.get(name, title_of(name))
    page = SHARED_DOCUMENTATION_PAGES.get(name, name)
    mark = "🟡" if refactoring.is_experimental else "✅"
    return f"| [{title}](docs/{page}.md) | {mark} |\n"


def status_table() -> str:
    rows = "".join(status_row(refactoring) for refactoring in REFACTORINGS)
    return f"| Refactoring | Status |\n|---|:-:|\n{rows}"


def test_the_status_table_lists_every_refactoring():
    if os.environ.get("RIKTIG_WRITE_EXPECTED"):
        STATUS_TABLE.write_bytes(status_table().encode("utf-8"))

    assert STATUS_TABLE.read_text(encoding="utf-8") == status_table()


def test_the_readme_has_the_current_status_table():
    readme = (REPOSITORY / "README.md").read_text(encoding="utf-8")

    embedded = (
        "<!-- include: refactoring-status. path: /docs/refactoring-status.include.md -->\n"
        f"{status_table()}"
        "<!-- endInclude -->\n"
    )

    assert embedded in readme, "Run `mise run mdsnippets`."


def test_the_skill_has_each_refactoring_once_in_the_table_for_its_status():
    skill = (REPOSITORY / "src/riktigrefactor/SKILL.md").read_text(encoding="utf-8")
    after_stable_heading = skill.split("\n## Refactorings\n")[1]
    stable, after_experimental_heading = after_stable_heading.split(
        "\n## Experimental refactorings\n"
    )
    experimental = after_experimental_heading.split("\n### ")[0]

    def names_in_rows(section: str) -> list[str]:
        return sorted(re.findall(r"^\| `([a-z-]+)", section, re.MULTILINE))

    def names_with_status(is_experimental: bool) -> list[str]:
        return sorted(
            refactoring.name
            for refactoring in REFACTORINGS
            if refactoring.is_experimental == is_experimental
        )

    assert names_in_rows(stable) == names_with_status(is_experimental=False)
    assert names_in_rows(experimental) == names_with_status(is_experimental=True)
