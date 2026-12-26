"""A name in an option of a batch means what has it in the original files."""

import json

import pytest

from riktigrefactor.batch import parse_actions, run_batch
from riktigrefactor.names_in_options import (
    OPTIONS_WITH_EXISTING_NAMES,
    OPTIONS_WITH_NEW_NAMES,
)
from riktigrefactor.tool_descriptions import OPTIONS
from riktigrefactor.workspace import Workspace

_PROGRAM = """\
def minus(first, second):
    return first - second


def other(third):
    return third


assert minus(5, 3) == 2
"""
_REORDER = ("reorder-parameters", (1, 5), {"parameters": ["second", "first"]})
_FIRST_TO_SECOND = ("rename", (1, 11), {"newName": "second"})
_SECOND_TO_FIRST = ("rename", (1, 18), {"newName": "first"})


def _run(*actions, best_effort=False):
    lines = [
        json.dumps(
            {
                "refactoring": refactoring,
                "location": {
                    "file": "main.py",
                    "start": {"line": line, "column": column},
                },
                "options": options,
            }
        )
        for refactoring, (line, column), options in actions
    ]
    workspace = Workspace.from_texts("/project", {"main.py": _PROGRAM})
    return run_batch(
        parse_actions("\n".join(lines), workspace),
        workspace,
        best_effort=best_effort,
        allow_experimental=True,
    )


def _conflicts(result):
    return [
        (action.result.reasons[0].code, action.conflicts_with)
        for action in result.actions
        if action.result.status == "refused"
    ]


def test_names_that_a_swap_exchanges():
    result = _run(_FIRST_TO_SECOND, _SECOND_TO_FIRST, _REORDER)

    assert _conflicts(result) == [("batch-semantic-conflict", (1, 2))]
    assert "the name first, second in an option" in (
        result.actions[2].result.reasons[0].message
    )


@pytest.mark.parametrize("new_name", ["total", "first"])
def test_the_later_action_is_refused(new_name):
    rename = ("rename", (5, 11), {"newName": new_name})
    if new_name == "total":
        rename = ("rename", (1, 11), {"newName": new_name})

    assert _conflicts(_run(_REORDER, rename)) == [("batch-semantic-conflict", (1,))]
    assert _conflicts(_run(rename, _REORDER)) == [("batch-semantic-conflict", (1,))]


def test_a_rename_of_another_name_is_no_conflict():
    result = _run(("rename", (5, 11), {"newName": "total"}), _REORDER)

    assert _conflicts(result) == []


def test_every_option_that_is_text_is_known_to_hold_names_or_not():
    options_without_names = {"exclude", "pass"}
    options_with_text = {
        name
        for name, schema in OPTIONS.items()
        if isinstance(schema, dict) and schema["type"] != "boolean"
    }

    assert options_with_text - options_without_names <= (
        OPTIONS_WITH_EXISTING_NAMES | OPTIONS_WITH_NEW_NAMES
    )
