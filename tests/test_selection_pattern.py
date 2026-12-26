import json
from dataclasses import replace

import pytest
from inline_approval import verify_inline

from riktigrefactor import cli
from riktigrefactor.batch import BatchRequestError, parse_actions, run_actions_together
from riktigrefactor.extract_iife import extract_iife
from riktigrefactor.inline_function import inline_function
from riktigrefactor.inline_variable import inline_variable
from riktigrefactor.move_to_module_level import move_to_module_level
from riktigrefactor.protocol import (
    ExtractIifeRequest,
    InlineFunctionRequest,
    InlineVariableRequest,
    MoveToModuleLevelRequest,
    Position,
    RemoveDeadAssignmentRequest,
    RenameRequest,
    ReturnFromEachBranchRequest,
    SplitVariableRequest,
)
from riktigrefactor.remove_dead_assignment import remove_dead_assignment
from riktigrefactor.rename import rename
from riktigrefactor.return_from_each_branch import return_from_each_branch
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.split_variable import split_variable
from riktigrefactor.workspace import Workspace

PROGRAM = "def f(a, b):\n    count = 0\n    other = 0\n    return (a +\n            b + count + other)\n"
CURSOR_ON_COUNT = (Position(2, 5), Position(2, 5))
RANGE_OF_SUM = (Position(4, 13), Position(5, 30))


def workspace_of(text=PROGRAM):
    return Workspace.from_texts("root", {"main.py": text})


def refusal_code_and_message(pattern, start, end, text=PROGRAM):
    result = rename(
        RenameRequest("main.py", start, "total", selection_pattern=pattern),
        workspace_of(text),
    )
    if start != end:
        result = extract_iife(
            ExtractIifeRequest("main.py", start, end, selection_pattern=pattern),
            workspace_of(text),
        )
    if result.status == "success":
        return None, ""
    return result.reasons[0].code, result.reasons[0].message


@pytest.mark.parametrize(
    "pattern", ["count", "c.*t", "(?:co)unt", "(count) = 0", r"def f.*?(count) = 0"]
)
def test_a_cursor_accepts_a_pattern_for_the_identifier_at_it(pattern):
    assert refusal_code_and_message(pattern, *CURSOR_ON_COUNT)[0] is None


def test_a_cursor_may_be_anywhere_in_the_identifier():
    assert refusal_code_and_message("count", Position(2, 9), Position(2, 9))[0] is None


@pytest.mark.parametrize(
    "pattern", ["coun", "other", "count = 0", "(other) = 0", "(coun)t"]
)
def test_a_cursor_refuses_a_pattern_for_something_else(pattern):
    assert (
        refusal_code_and_message(pattern, *CURSOR_ON_COUNT)[0]
        == "selection-pattern-mismatch"
    )


def test_a_group_tells_occurrences_apart():
    """
    The selectionPattern '(count) = 0' does not describe the location. The text at the location is 'count'. It matches at 2:5-2:10.
    """
    text = "def f():\n    count = 0\n    return count\n"
    assert (
        refusal_code_and_message("(count) = 0", Position(2, 5), Position(2, 5), text)[0]
        is None
    )
    code, message = refusal_code_and_message(
        "(count) = 0", Position(3, 12), Position(3, 12), text
    )
    assert code == "selection-pattern-mismatch"
    verify_inline(message)


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"])
def test_dot_matches_line_breaks_which_are_matched_as_newline(line_break):
    workspace = workspace_of(PROGRAM.replace("\n", line_break))
    request = ExtractIifeRequest(
        "main.py", *RANGE_OF_SUM, selection_pattern="a \\+\n +b.*other"
    )
    check_selection_pattern(request, workspace)


@pytest.mark.parametrize(
    "pattern", ["^    (count) = 0$", "\\n    (count) = 0\\n", "^ +(count)"]
)
def test_caret_and_dollar_match_at_each_line(pattern):
    assert refusal_code_and_message(pattern, *CURSOR_ON_COUNT)[0] is None


def test_the_start_of_the_file_is_still_written_backslash_a():
    assert (
        refusal_code_and_message("\\A +(count)", *CURSOR_ON_COUNT)[0]
        == "selection-pattern-mismatch"
    )


def test_a_range_pattern_must_match_the_whole_selection():
    """
    The selectionPattern 'a \\\\+' does not describe the location. The text at the location is 'a +\\n            b + count + other'. It matches at 4:13-4:16.
    """
    code, message = refusal_code_and_message("a \\+", *RANGE_OF_SUM)
    assert code == "selection-pattern-mismatch"
    verify_inline(message)


def test_a_mismatch_lists_where_the_pattern_matches():
    """
    The selectionPattern 'other' does not describe the location. The text at the location is 'count'. It matches at 3:5-3:10, 5:25-5:30.
    """
    code, message = refusal_code_and_message("other", *CURSOR_ON_COUNT)
    verify_inline(message)


@pytest.mark.parametrize("pattern", ["(count", "(co)(unt)"])
def test_a_bad_pattern_is_refused(pattern):
    assert (
        refusal_code_and_message(pattern, *CURSOR_ON_COUNT)[0]
        == "invalid-selection-pattern"
    )


@pytest.mark.parametrize(
    "refactoring, request_class",
    [
        (inline_function, InlineFunctionRequest),
        (inline_variable, InlineVariableRequest),
        (move_to_module_level, MoveToModuleLevelRequest),
        (remove_dead_assignment, RemoveDeadAssignmentRequest),
        (return_from_each_branch, ReturnFromEachBranchRequest),
        (
            split_variable,
            lambda file, position, selection_pattern: SplitVariableRequest(
                file, position, "renamed", selection_pattern, experimental=True
            ),
        ),
    ],
)
def test_every_cursor_refactoring_checks_the_pattern_first(refactoring, request_class):
    request = replace(
        request_class("main.py", Position(1, 1), selection_pattern="nothing"),
        experimental=True,
    )
    assert (
        refactoring(request, workspace_of()).reasons[0].code
        == "selection-pattern-mismatch"
    )


def test_the_pattern_is_part_of_the_request_json():
    request = RenameRequest(
        "main.py", Position(2, 5), "total", selection_pattern="count"
    )
    assert request.to_json("root")["location"]["selectionPattern"] == "count"
    without_pattern = RenameRequest("main.py", Position(2, 5), "total")
    assert "selectionPattern" not in without_pattern.to_json("root")["location"]


def batch_line(request):
    return json.dumps(request.to_json("."))


@pytest.mark.parametrize(
    "request_with_wrong_pattern",
    [
        RenameRequest("main.py", Position(2, 5), "total", selection_pattern="other"),
        ExtractIifeRequest("main.py", *RANGE_OF_SUM, selection_pattern="other"),
    ],
)
def test_batch_lines_check_the_pattern(request_with_wrong_pattern):
    actions = parse_actions(batch_line(request_with_wrong_pattern))
    result = run_actions_together(actions, workspace_of())
    assert result.actions[0].result.reasons[0].code == "selection-pattern-mismatch"


def test_a_batch_pattern_that_is_not_a_string_is_an_error():
    line = batch_line(RenameRequest("main.py", Position(2, 5), "total")).replace(
        '"file":', '"selectionPattern": 1, "file":'
    )
    with pytest.raises(BatchRequestError):
        parse_actions(line)


def test_the_command_line_checks_the_pattern(tmp_path, capsys):
    (tmp_path / "app.py").write_bytes(b"count = 1\nprint(count)\n")
    arguments = [
        "rename",
        "--workspace",
        str(tmp_path),
        "--file",
        "app.py",
        "--at",
        "1:1",
        "--new-name",
        "n",
    ]
    assert cli.main([*arguments, "--selection-pattern", "print"]) == cli.EXIT_REFUSED
    assert "selection-pattern-mismatch" in capsys.readouterr().err
    assert cli.main([*arguments, "--selection-pattern", "count"]) == cli.EXIT_SUCCESS


def test_skill_prints_the_packaged_skill(capsys):
    assert cli.main(["skill"]) == cli.EXIT_SUCCESS
    printed = capsys.readouterr().out
    assert printed.startswith("---\nname: ")
    assert "--selection-pattern" in printed


def test_install_prints_instructions_to_install_a_stub_skill_that_runs_the_skill_command(
    capsys,
):
    assert cli.main(["install"]) == cli.EXIT_SUCCESS
    captured = capsys.readouterr()
    assert captured.err == ""
    assert (
        captured.out
        == """\
# Install the riktig-py skill

1. Ask the user: install it for this directory only, or globally?
1. Install a skill named `riktig-py`, the way you (the AI agent) do it.
   Use everything below the line as its contents.

---

---
name: riktig-py
description: Use when renaming, extracting, inlining, or moving Python code. riktig-py makes behavior-preserving refactorings, or refuses.
---

Run `riktig-py skill` and follow what it prints.
"""
    )


def test_help_tells_ai_agents_to_run_skill(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "riktig-py skill" in capsys.readouterr().out
