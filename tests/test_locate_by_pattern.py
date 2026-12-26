"""Locating by pattern: a location given only by its selectionPattern (the specification's request-and-result-protocol.md)."""

import json

import pytest
from inline_approval import verify_inline

from riktigrefactor import cli
from riktigrefactor.batch import BatchRequestError, parse_actions, run_actions_together
from riktigrefactor.protocol import Location, Position, RefusalError
from riktigrefactor.selection_pattern import check_location_pattern, locate_by_pattern
from riktigrefactor.workspace import Workspace

PROGRAM = "def f(a, b):\n    count = 0\n    other = 0\n    return (a +\n            b + count + other)\n"


def workspace_of(text=PROGRAM):
    return Workspace.from_texts("root", {"main.py": text})


def located(pattern, is_range, text=PROGRAM):
    location = locate_by_pattern("main.py", pattern, is_range, workspace_of(text))
    if is_range:
        return f"{location.start.line}:{location.start.column}-{location.end.line}:{location.end.column}"
    assert location.start == location.end
    return f"{location.start.line}:{location.start.column}"


def refusal(pattern, is_range=False, text=PROGRAM):
    with pytest.raises(RefusalError) as refused:
        locate_by_pattern("main.py", pattern, is_range, workspace_of(text))
    return refused.value


@pytest.mark.parametrize(
    "pattern, cursor",
    [
        ("(count) = 0", "2:5"),
        (r"\+ (count)", "5:17"),
        ("^def (f)", "1:5"),
        ("(b)\\):", "1:10"),
    ],
)
def test_a_cursor_is_at_the_start_of_the_group(pattern, cursor):
    assert located(pattern, is_range=False) == cursor


@pytest.mark.parametrize(
    "pattern, range_",
    [
        (r"return \((a \+.*?other)\)", "4:13-5:30"),
        (r"(b \+ count)", "5:13-5:22"),
    ],
)
def test_a_range_is_the_whole_group(pattern, range_):
    assert located(pattern, is_range=True) == range_


@pytest.mark.parametrize("line_break", ["\r\n", "\r"])
def test_positions_are_in_the_file_as_it_is_whatever_its_line_breaks(line_break):
    text = PROGRAM.replace("\n", line_break)
    assert (
        located(r"return \((a \+\n.*?other)\)", is_range=True, text=text) == "4:13-5:30"
    )
    assert located(r"\+ (count)", is_range=False, text=text) == "5:17"


def test_the_location_keeps_the_pattern_and_passes_its_check():
    location = locate_by_pattern("main.py", "(count) = 0", False, workspace_of())
    assert location == Location(
        "main.py", Position(2, 5), Position(2, 5), "(count) = 0"
    )
    check_location_pattern(location, workspace_of())


def test_a_pattern_that_matches_nowhere_is_refused():
    """
    pattern-not-found: The selectionPattern '(total) = 0' matches nowhere in main.py.
    """
    verify_inline(str(refusal("(total) = 0")))


def test_a_pattern_that_matches_more_than_once_is_refused_with_the_places():
    """
    pattern-ambiguous: The selectionPattern '(\\\\w+) = 0' matches 2 times in main.py, at 2:5-2:10, 3:5-3:10.
    """
    verify_inline(str(refusal(r"(\w+) = 0")))


def test_matches_are_counted_as_re_finditer_finds_them_so_they_do_not_overlap():
    assert located("(aa)", is_range=True, text="x = 'aaa'\n") == "1:6-1:8"


def test_a_match_whose_group_takes_no_part_does_not_count():
    assert located("(x)? = 1", is_range=False, text="x = 1\ny = 1\n") == "1:1"


@pytest.mark.parametrize(
    "pattern, is_range, message",
    [
        ("(coun)t = 0", False, "at 2:5-2:9, but it holds 'coun', which is not a whole"),
        ("(count = 0)", False, "'count = 0', which is not a whole identifier"),
        ("()count = 0", False, "at 2:5-2:5, but it is empty"),
        ("()count = 0", True, "at 2:5-2:5, but it is empty"),
    ],
)
def test_a_group_that_is_not_the_whole_target_is_refused(pattern, is_range, message):
    refused = refusal(pattern, is_range)
    assert refused.code == "selection-pattern-mismatch"
    assert message in str(refused)


def test_characters_outside_the_basic_plane_count_as_one_column():
    text = "count = 1\r\nprint('\U0001f600', count)\r\n"
    assert located("', (count)", is_range=False, text=text) == "2:12"


def test_the_anchors_match_at_each_line_of_a_file_with_crlf():
    assert located("^(b) = 2$", is_range=False, text="a = 1\r\nb = 2\r\n") == "2:1"


@pytest.mark.parametrize("pattern", ["count = 0", "(count", "(co)(unt)"])
def test_a_pattern_without_exactly_one_group_is_invalid(pattern):
    assert refusal(pattern).code == "invalid-selection-pattern"


def batch_line(location, refactoring="rename", options=None):
    return json.dumps(
        {
            "refactoring": refactoring,
            "location": location,
            "options": options or {"newName": "total"},
        }
    )


def test_a_batch_finds_a_location_from_its_pattern_in_the_snapshot():
    [action] = parse_actions(
        batch_line({"file": "main.py", "selectionPattern": "(count) = 0"}),
        workspace_of(),
    )
    assert (action.request.position, action.request.selection_pattern) == (
        Position(2, 5),
        "(count) = 0",
    )


def test_a_batch_action_whose_pattern_is_not_found_is_refused_alone():
    """
    {"line": 1, "refactoring": "rename", "status": "refused", "reasons": [{"code": "pattern-not-found", "message": "The selectionPattern '(total) = 0' matches nowhere in main.py.", "suggestion": "Correct the selectionPattern from the code as it is."}]}
    """
    actions = parse_actions(
        batch_line({"file": "main.py", "selectionPattern": "(total) = 0"}),
        workspace_of(),
    )
    result = run_actions_together(actions, workspace_of(), best_effort=True)
    verify_inline(json.dumps(result.actions[0].to_json()))


def test_a_batch_needs_the_workspace_to_find_a_location_from_its_pattern():
    with pytest.raises(BatchRequestError, match="selectionPattern"):
        parse_actions(
            batch_line({"file": "main.py", "selectionPattern": "(count) = 0"})
        )


def command_line_project(tmp_path, text="def f(a, b):\n    return a * b + 1\n"):
    (tmp_path / "app.py").write_bytes(text.encode())
    return ["--workspace", str(tmp_path), "--file", "app.py", "--apply"]


def test_the_command_line_takes_a_range_from_the_pattern_alone(tmp_path):
    arguments = [
        "extract-variable",
        "--experimental",
        *command_line_project(tmp_path),
        "--new-name",
        "product",
    ]
    assert (
        cli.main([*arguments, "--selection-pattern", r"return (a \* b)"])
        == cli.EXIT_SUCCESS
    )
    assert (
        tmp_path / "app.py"
    ).read_text() == "def f(a, b):\n    product = a * b\n    return product + 1\n"


def test_the_command_line_takes_a_cursor_from_the_pattern_alone(tmp_path):
    arguments = ["rename", *command_line_project(tmp_path), "--new-name", "x"]
    assert (
        cli.main([*arguments, "--selection-pattern", r"def f\((a)"]) == cli.EXIT_SUCCESS
    )
    assert (tmp_path / "app.py").read_text() == "def f(x, b):\n    return x * b + 1\n"


def test_the_commit_message_holds_the_position_that_the_pattern_found(tmp_path, capsys):
    """
    Refactor: extract-method python app.py:2:12-2:17 {"newName":"product"}
    """
    arguments = ["extract-method", *command_line_project(tmp_path)]
    arguments += ["--new-name", "product", "--commit-message"]
    arguments += ["--selection-pattern", r"return (a \* b)"]
    assert cli.main(arguments) == cli.EXIT_SUCCESS
    [trailer] = [
        line
        for line in capsys.readouterr().out.splitlines()
        if line.startswith("Refactor: ")
    ]
    verify_inline(trailer)


def test_the_command_line_refuses_an_ambiguous_pattern(tmp_path, capsys):
    arguments = ["rename", *command_line_project(tmp_path), "--new-name", "x"]
    assert cli.main([*arguments, "--selection-pattern", "(a)"]) == cli.EXIT_REFUSED
    assert (
        "refused [pattern-ambiguous]: The selectionPattern '(a)' matches 2 times"
        in capsys.readouterr().err
    )


def test_the_command_line_needs_the_file_to_find_the_location_from_the_pattern(
    tmp_path, capsys
):
    command_line_project(tmp_path)
    arguments = [
        "rename",
        "--workspace",
        str(tmp_path),
        "--new-name",
        "x",
        "--selection-pattern",
        "(a)",
    ]
    assert cli.main(arguments) == cli.EXIT_ERROR
    assert "--file is required" in capsys.readouterr().err


def test_markers_in_the_file_come_before_the_pattern(tmp_path):
    arguments = [
        "rename",
        *command_line_project(tmp_path, "a = 1\nb = a  # |a\n"),
        "--new-name",
        "x",
    ]
    assert cli.main([*arguments, "--selection-pattern", "(b) = "]) == cli.EXIT_REFUSED
    assert cli.main([*arguments, "--selection-pattern", "= (a)"]) == cli.EXIT_SUCCESS
    assert (tmp_path / "app.py").read_text() == "x = 1\nb = x\n"
