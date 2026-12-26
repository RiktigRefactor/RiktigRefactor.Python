import argparse
import json

import pytest

from riktigrefactor.batch import parse_actions, run_actions_together
from riktigrefactor.cli import build_argument_parser
from riktigrefactor.refactorings import REFACTORINGS
from riktigrefactor.workspace import Workspace


def test_the_command_line_has_a_subcommand_for_every_refactoring_and_no_other():
    subparsers = next(
        action
        for action in build_argument_parser()._actions
        if isinstance(action, argparse._SubParsersAction)
    )
    assert list(subparsers.choices) == [
        *(refactoring.name for refactoring in REFACTORINGS),
        "explain-refusal",
        "mcp",
        "skill",
        "install",
        "report-issue",
        "doctor",
    ]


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
    result = run_actions_together(
        actions, workspace, best_effort=True, allow_experimental=True
    )
    new_program = workspace.apply_edits(result.edits).get("main.py", program)
    exec(compile(new_program, "main.py", "exec"), {})
    return result, new_program


def test_an_action_that_creates_a_file_is_refused():
    program = "def f():\n    return 1\n\n\nassert f() == 1\n"
    workspace = Workspace.from_texts("/project", {"main.py": program})
    actions = parse_actions(
        json.dumps(
            request("move-to-module", (1, 5), target="helpers", createTarget=True)
        )
    )
    result = run_actions_together(
        actions, workspace, best_effort=True, allow_experimental=True
    )
    assert [action.result.reasons[0].code for action in result.actions] == [
        "not-implemented"
    ]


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
            request("extract-constant", (7, 16), (7, 17), newName="FACTOR"),
            request("extract-constant", (7, 20), (7, 21), newName="OFFSET"),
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
    result, _ = run_and_execute(
        TWO_FUNCTIONS, [request("inline-variable", (2, 5)), second]
    )
    assert statuses(result) == ["success", "refused"]
    assert result.actions[1].conflicts_with == (1,)


def test_a_missing_option_makes_the_line_not_a_request():
    with pytest.raises(Exception, match="line 1.*newName"):
        parse_actions(json.dumps(request("extract-variable", (1, 1))))


UNROLLED = (
    "def score(first, second):\n"
    "    result = ''\n"
    "    if 1 == 1:\n"
    "        points = first\n"
    "    else:\n"
    "        result += '-'\n"
    "        points = second\n"
    "    result += str(points)\n"
    "    if 2 == 1:\n"
    "        points = first\n"
    "    else:\n"
    "        result += '-'\n"
    "        points = second\n"
    "    result += str(points)\n"
    "    return result\n"
    "\n"
    "\n"
    "assert score(1, 3) == '1-3'\n"
)


def test_constant_conditions_simplify_together_with_a_rename_inside_the_kept_branches():
    result, new_program = run_and_execute(
        UNROLLED,
        [
            request("simplify-constant-condition", (3, 5)),
            request("simplify-constant-condition", (9, 5)),
            request("rename", (4, 9), newName="score_points"),
        ],
    )
    assert statuses(result) == ["success", "success", "success"]
    assert new_program == (
        "def score(first, second):\n"
        "    result = ''\n"
        "    score_points = first\n"
        "    result += str(score_points)\n"
        "    result += '-'\n"
        "    score_points = second\n"
        "    result += str(score_points)\n"
        "    return result\n"
        "\n"
        "\n"
        "assert score(1, 3) == '1-3'\n"
    )


REASSIGNED = (
    "def f():\n"
    "    n = 1\n"
    "    a = n + 1\n"
    "    n = 2\n"
    "    return a, n * 3\n"
    "\n"
    "\n"
    "assert f() == (2, 6)\n"
)


def test_a_split_and_a_rename_apply_together():
    result, new_program = run_and_execute(
        REASSIGNED,
        [
            request("split-variable", (4, 5), newName="m"),
            request("rename", (3, 5), newName="b"),
        ],
    )
    assert statuses(result) == ["success", "success"]
    assert "    b = n + 1\n    m = 2\n    return b, m * 3\n" in new_program


def test_a_split_and_a_rename_to_the_same_name_conflict():
    result, _ = run_and_execute(
        REASSIGNED,
        [
            request("split-variable", (4, 5), newName="b"),
            request("rename", (3, 5), newName="b"),
        ],
    )
    assert statuses(result) == ["refused", "success"]
    assert result.actions[0].result.reasons[0].code == "batch-semantic-conflict"


AGE_CHECK = (
    "def price(args, age):\n"
    "    if age is not None and age < 6:\n"
    "        return 0\n"
    "    return 35\n"
    "\n"
    "\n"
    "assert price({}, None) == 35 and price({}, 4) == 0 and price({}, 9) == 35\n"
)


def test_split_and_condition_and_a_rename_in_the_condition_apply_together():
    result, new_program = run_and_execute(
        AGE_CHECK,
        [
            request("split-and-condition", (2, 5)),
            request("rename", (1, 17), newName="years"),
        ],
    )
    assert statuses(result) == ["success", "success"]
    assert (
        "    if years is not None:\n        if years < 6:\n            return 0\n"
        in new_program
    )


NESTED_AGE_CHECK = (
    "def price(args, age):\n"
    "    if age is not None:\n"
    "        if age < 6:\n"
    "            return 0\n"
    "    return 35\n"
    "\n"
    "\n"
    "assert price({}, None) == 35 and price({}, 4) == 0 and price({}, 9) == 35\n"
)


def test_join_nested_ifs_and_a_rename_in_both_conditions_apply_together():
    result, new_program = run_and_execute(
        NESTED_AGE_CHECK,
        [
            request("join-nested-ifs", (2, 5)),
            request("rename", (1, 17), newName="years"),
        ],
    )
    assert statuses(result) == ["success", "success"]
    assert "    if years is not None and years < 6:\n        return 0\n" in new_program
