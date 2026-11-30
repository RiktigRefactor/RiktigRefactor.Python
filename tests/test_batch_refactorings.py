import argparse
import json

import pytest

from riktigrefactor.batch import parse_actions, run_batch
from riktigrefactor.batch_refactorings import BATCH_REFACTORINGS
from riktigrefactor.cli import build_argument_parser
from riktigrefactor.workspace import Workspace


def test_batch_accepts_every_refactoring_of_the_command_line():
    subparsers = next(
        action for action in build_argument_parser()._actions if isinstance(action, argparse._SubParsersAction)
    )
    assert set(subparsers.choices) - {"batch", "skill"} == {"rename", *BATCH_REFACTORINGS}


def request(refactoring, start, end=None, **options):
    position = {"line": start[0], "column": start[1]}
    end_position = position
    if end is not None:
        end_position = {"line": end[0], "column": end[1]}
    location = {"file": "main.py", "start": position, "end": end_position}
    return {"refactoring": refactoring, "location": location, "options": options}


def run_and_execute(program, requests):
    exec(compile(program, "main.py", "exec"), {})
    workspace = Workspace.from_texts("/project", {"main.py": program})
    actions = parse_actions("\n".join(json.dumps(one) for one in requests))
    result = run_batch(actions, workspace, best_effort=True)
    new_program = workspace.apply_edits(result.edits).get("main.py", program)
    exec(compile(new_program, "main.py", "exec"), {})
    return result, new_program


def statuses(result):
    return [action.result.status for action in result.actions]


TWO_FUNCTIONS = (
    "def f(a):\n"
    "    b = a + 1\n"
    "    return b\n"
    "\n"
    "\n"
    "def g(c):\n"
    "    return c * 2 + 3\n"
    "\n"
    "\n"
    "assert f(1) == 2 and g(1) == 5\n"
)


def test_different_refactorings_and_a_rename_apply_together():
    result, new_program = run_and_execute(
        TWO_FUNCTIONS,
        [
            request("inline-variable", (2, 5)),
            request("extract-variable", (7, 12), (7, 17), newName="doubled"),
            request("rename", (1, 7), newName="number"),
        ],
    )
    assert statuses(result) == ["success", "success", "success"]
    assert "return number + 1" in new_program
    assert "doubled = c * 2" in new_program


def test_two_constants_inserted_at_the_same_place_both_apply():
    result, new_program = run_and_execute(
        TWO_FUNCTIONS,
        [
            request("extract-constant", (7, 16), (7, 17), name="FACTOR"),
            request("extract-constant", (7, 20), (7, 21), name="OFFSET"),
        ],
    )
    assert statuses(result) == ["success", "success"]
    assert "return c * FACTOR + OFFSET" in new_program


@pytest.mark.parametrize(
    "second",
    [
        request("inline-variable", (2, 5)),
        request("extract-variable", (2, 9), (2, 14), newName="total"),
    ],
)
def test_an_action_on_text_that_another_replaces_is_refused(second):
    result, _ = run_and_execute(TWO_FUNCTIONS, [request("inline-variable", (2, 5)), second])
    assert statuses(result) == ["success", "refused"]
    assert result.actions[1].conflicts_with == (1,)


def test_a_missing_option_makes_the_line_not_a_request():
    with pytest.raises(Exception, match="line 1.*newName"):
        parse_actions(json.dumps(request("extract-variable", (1, 1))))
