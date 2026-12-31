"""Each refactoring asks the one checker of every effect that it has; see docs/effects.md.

A pass that finds a new observer of an effect adds it to the checker, and every refactoring listed here has it then.
A refactoring that gets an effect is added to the row, and to `NOT_ASKED_YET` only with an entry in TODO.md.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import riktigrefactor

PACKAGE = Path(riktigrefactor.__file__).parent

# The extractions share `Extraction` in extract_iife.py, so its module stands for Extract Method and Extract Generator.
CHECKERS_BY_EFFECT = {
    "the code runs in another function, or in another module": {
        "FUNCTIONS_THAT_ASK_WHICH_MODULE_CALLS": ["inline_function"],
        "FUNCTIONS_THAT_SEE_THE_RUNNING_FRAME": [
            "introduce_parameter",
            "move_to_module",
        ],
        "call_that_asks_which_module_calls": ["extract_iife", "move_static_member"],
    },
    "a global of a module is bound later, or under another name": {
        "names_in_annotations_kept_as_text": ["rename", "extract_iife"],
        "string_naming_a_saved_object": ["extract_iife", "names_given_to_factories"],
        "check_no_saved_name": ["rename"],
        "role_of_a_module_global": ["rename", "extract_iife", "members_with_a_role"],
    },
    "a class gets or loses a name": {
        "may_be_used_by_standard_base": [
            "class_families",
            "objects_given_to_libraries",
        ],
        "where_given_to_a_library": ["move_static_member", "members_with_a_role"],
    },
    "the workspace gets a file": {
        "check_nothing_lists_files": ["move_static_member", "move_to_module"],
    },
}
NOT_ASKED_YET = {
    ("check_no_saved_name", "move_static_member"),
    ("check_no_saved_name", "move_to_module"),
    ("names_in_annotations_kept_as_text", "move_static_member"),
}
"""Each is in TODO.md."""

ASKED = [
    (checker, module)
    for checkers in CHECKERS_BY_EFFECT.values()
    for checker, modules in checkers.items()
    for module in modules
]


@pytest.mark.parametrize(("checker", "module"), ASKED)
def test_the_refactoring_asks_the_checker_of_its_effect(
    checker: str, module: str
) -> None:
    assert checker in (PACKAGE / f"{module}.py").read_text(encoding="utf-8")


@pytest.mark.parametrize(("checker", "module"), sorted(NOT_ASKED_YET))
def test_a_gap_that_is_closed_leaves_the_list(checker: str, module: str) -> None:
    assert checker not in (PACKAGE / f"{module}.py").read_text(encoding="utf-8")
