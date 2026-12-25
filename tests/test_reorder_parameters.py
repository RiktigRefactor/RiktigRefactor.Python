"""What the cases of Reorder Parameters cannot show: every reason of a refusal, warnings that are not there, the
command line, the protocol, batches, and commit messages."""

import json
from textwrap import dedent

import pytest
from inline_approval import verify_inline
from test_batch_refactorings import request, run_and_execute, statuses

from riktigrefactor import cli
from riktigrefactor.protocol import (
    Position,
    Refused,
    ReorderParametersRequest,
    Success,
)
from riktigrefactor.reorder_parameters import reorder_parameters
from riktigrefactor.version import VERSION
from riktigrefactor.workspace import Workspace

COLLECTING = dedent("""\
    def join(a, b, *rest):
        return a, b, rest


    def call(order):
        join(order.a, order.b, 1)
        join(1, 2, 3)
        join(order.a, order.b)
        return join(order.c, order.d, 4)
    """)
"""What `*rest` collects keeps the arguments before it from being named, so the first and last call block."""


def reorder(program, *parameters, allow=False):
    return reorder_parameters(
        ReorderParametersRequest(
            "main.py", Position(1, 5), parameters, allow, experimental=True
        ),
        Workspace.from_texts("/project", {"main.py": program}),
    )


def test_every_blocking_call_is_reported():
    result = reorder(COLLECTING, "b", "a", "rest")
    assert isinstance(result, Refused)
    assert [(r.code, r.location.start.line) for r in result.reasons] == [
        ("evaluation-order", 6),
        ("evaluation-order", 9),
    ]
    for reason in result.reasons:
        assert "Extract Variable" in reason.suggestion
        assert "allowEvaluationOrderChanges" in reason.suggestion
        assert "--allow-evaluation-order-changes" in reason.suggestion


def test_only_a_call_whose_order_of_evaluation_changes_has_a_warning():
    result = reorder(COLLECTING, "b", "a", "rest", allow=True)
    assert isinstance(result, Success)
    assert [
        (warning.code, warning.location and warning.location.start.line)
        for warning in result.warnings
    ] == [
        ("evaluation-order-changed", 6),
        ("evaluation-order-changed", 9),
        ("visible-outside-workspace", 1),
    ]


def test_a_call_that_can_be_named_is_named_without_a_warning():
    program = "def _join(a, b):\n    return a, b\n\n\n_join(len(''), len('x'))\n"
    result = reorder(program, "b", "a", allow=True)
    assert result.warnings == ()
    assert result.edits[-1].new_text == "a=len(''), b=len('x')"


def test_the_option_does_not_lift_another_refusal():
    program = "def join(a, b):\n    return a, b\n\n\nprint(join)\n"
    result = reorder(program, "b", "a", allow=True)
    assert [reason.code for reason in result.reasons] == ["calls-not-traced"]


def test_a_method_is_refused_whatever_the_order():
    program = "class C:\n    def join(self, a, b):\n        return a, b\n"
    result = reorder_parameters(
        ReorderParametersRequest(
            "main.py", Position(2, 9), ("b", "a"), experimental=True
        ),
        Workspace.from_texts("/project", {"main.py": program}),
    )
    assert [reason.code for reason in result.reasons] == ["calls-not-traced"]


# ---- the command line and the protocol -----------------------------------------------------------------------


@pytest.fixture
def collecting_project(tmp_path):
    (tmp_path / "main.py").write_bytes(COLLECTING.encode())
    return tmp_path


def run_cli(project, *flags):
    command = ["reorder-parameters", "--experimental", "--workspace", str(project)]
    location = ["--file", "main.py", "--at", "1:5"]
    return cli.main([*command, *location, "--parameters", "b", "a", "rest", *flags])


def test_the_command_line_applies_the_change(collecting_project):
    """
    def join(b, a, *rest):
        return a, b, rest


    def call(order):
        join(order.b, order.a, 1)
        join(2, 1, 3)
        join(a=order.a, b=order.b)
        return join(order.d, order.c, 4)
    """
    code = run_cli(collecting_project, "--allow-evaluation-order-changes", "--apply")
    assert code == cli.EXIT_SUCCESS
    verify_inline((collecting_project / "main.py").read_text(encoding="utf-8"))


def test_the_command_line_prints_every_blocking_call(collecting_project, capsys):
    assert run_cli(collecting_project, "--json") == cli.EXIT_REFUSED
    reasons = json.loads(capsys.readouterr().out)["reasons"]
    assert [reason["code"] for reason in reasons] == ["evaluation-order"] * 2


def test_the_request_survives_the_protocol():
    sent = ReorderParametersRequest(
        "main.py", Position(1, 5), ("b", "a"), True, experimental=True
    )
    assert sent.to_json("/project") == {
        "refactoring": "reorder-parameters",
        "workspace": "/project",
        "location": {
            "file": "main.py",
            "start": {"line": 1, "column": 5},
            "end": {"line": 1, "column": 5},
        },
        "options": {
            "parameters": ["b", "a"],
            "allowEvaluationOrderChanges": True,
            "experimental": True,
        },
    }


# ---- commit messages ---------------------------------------------------------------------------------------


def printed_commit_message(capsys):
    printed = capsys.readouterr().out
    message = printed[printed.index(" r Reorder ") - 1 :]
    return message.replace(VERSION, "VERSION")


def test_the_commit_message_of_a_result_that_relies_on_the_option(
    collecting_project, capsys
):
    """
    ! r Reorder Parameters of `join`

    Reorder Parameters across 1 file(s) (5 edit(s)).
    Behavior may change: relied on allowEvaluationOrderChanges; warned evaluation-order-changed, visible-outside-workspace.

    Refactor: reorder-parameters python main.py:1:5 {"allowEvaluationOrderChanges":true,"parameters":["b","a","rest"]}
    Refactor-Tool: riktig-py VERSION
    """
    run_cli(collecting_project, "--allow-evaluation-order-changes", "--commit-message")
    verify_inline(printed_commit_message(capsys))


def test_an_option_that_was_not_needed_keeps_the_proven_prefix(tmp_path, capsys):
    program = "def _join(a, b, *rest):\n    return a, b\n\n\n_join(len(''), len('x'))\n"
    (tmp_path / "main.py").write_bytes(program.encode())
    run_cli(tmp_path, "--allow-evaluation-order-changes", "--commit-message")
    message = printed_commit_message(capsys)
    assert message.startswith(". r Reorder Parameters of `_join`\n")
    assert "Behavior-preserving Reorder Parameters across" in message


def test_the_subject_names_the_function_where_it_is_defined(tmp_path, capsys):
    (tmp_path / "lib.py").write_bytes(b"def join(a, b, *rest):\n    return a, b\n")
    (tmp_path / "main.py").write_bytes(
        b"if (1, 2) == (1, 2):\n    from lib import join as j\n\nj(1, 2)\n"
    )
    command = ["reorder-parameters", "--experimental", "--workspace", str(tmp_path)]
    location = ["--file", "main.py", "--at", "4:1", "--commit-message"]
    cli.main([*command, *location, "--parameters", "b", "a", "rest"])
    assert "Reorder Parameters of `join`\n" in printed_commit_message(capsys)


# ---- batches -----------------------------------------------------------------------------------------------


DUPLICATES = dedent("""\
    def subtract(a, b):
        return a - b


    def minus(a, b):
        return a - b


    assert minus(5, 3) == 2
    assert subtract(5, 3) == 2
    """)


def test_a_rename_of_the_function_applies_together():
    result, new_program = run_and_execute(
        DUPLICATES,
        [
            request("reorder-parameters", (1, 5), parameters=["b", "a"]),
            request("rename", (1, 5), newName="difference"),
        ],
    )
    assert statuses(result) == ["success", "success"]
    assert "def difference(b, a):" in new_program
    assert "assert difference(3, 5) == 2" in new_program


def test_a_rename_of_a_parameter_conflicts_because_the_new_order_names_it():
    result, new_program = run_and_execute(
        DUPLICATES,
        [
            request("reorder-parameters", (1, 5), parameters=["b", "a"]),
            request("rename", (1, 14), newName="left"),
        ],
    )
    assert statuses(result) == ["refused", "success"]
    assert result.actions[0].result.reasons[0].code == "batch-semantic-conflict"
    assert "def subtract(left, b):" in new_program


def test_a_call_that_another_action_adds_is_not_left_in_the_old_order():
    result, new_program = run_and_execute(
        DUPLICATES,
        [
            request("reorder-parameters", (1, 5), parameters=["b", "a"]),
            request("replace-duplicate-function", (5, 5), keepName="subtract"),
        ],
    )
    assert statuses(result) == ["success", "refused"]
    assert result.actions[1].result.reasons[0].code == "batch-semantic-conflict"
    assert "assert minus(5, 3) == 2\nassert subtract(3, 5) == 2\n" in new_program


def test_the_orders_of_two_functions_change_together_in_nested_calls():
    program = DUPLICATES + "assert minus(9, subtract(5, 3)) == 7\n"
    result, new_program = run_and_execute(
        program,
        [
            request("reorder-parameters", (1, 5), parameters=["b", "a"]),
            request("reorder-parameters", (5, 5), parameters=["b", "a"]),
        ],
    )
    assert statuses(result) == ["success", "refused"]
    assert result.actions[1].result.reasons[0].code == "batch-edits-overlap"
    assert "assert minus(9, subtract(3, 5)) == 7" in new_program
