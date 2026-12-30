"""Requests with several locations: `keep` and `additionalOccurrences`, in JSON, on the command line, and marked."""

import json

import pytest

from riktigrefactor import cli
from riktigrefactor.batch import parse_actions, run_actions_together
from riktigrefactor.workspace import Workspace

SHAPES = """\
def area(a, b):
    return a * b


def size(a, b):
    return a * b


x = size(2, 3)
"""
SHAPES_AFTER = """\
def area(a, b):
    return a * b


x = area(2, 3)
"""
RATES = "def f():\n    return 7\n\n\ndef g(x):\n    return x - 7\n"
RATES_AFTER = (
    "RATE = 7\n\n\ndef f():\n    return RATE\n\n\ndef g(x):\n    return x - RATE\n"
)


def refactor(tmp_path, program, *arguments):
    (tmp_path / "app.py").write_bytes(program.encode())
    command = [*arguments, "--workspace", str(tmp_path), "--experimental", "--apply"]
    exit_code = cli.main(command)
    return exit_code, (tmp_path / "app.py").read_bytes().decode()


def replace_size(tmp_path, *arguments, program=SHAPES):
    command = ["replace-duplicate-function", "--file", "app.py", "--at", "5:5"]
    return refactor(tmp_path, program, *command, *arguments)


@pytest.mark.parametrize(
    "keep",
    [
        ["--keep-at", "1:5"],
        ["--keep-at", "1:5", "--keep-file", "app.py"],
        ["--keep-at", "1:5", "--keep-selection-pattern", "area"],
        ["--keep-selection-pattern", r"def (area)\("],
        ["--keep", "area"],
    ],
)
def test_the_command_line_gives_the_function_to_keep(tmp_path, keep):
    assert replace_size(tmp_path, *keep) == (cli.EXIT_SUCCESS, SHAPES_AFTER)


@pytest.mark.parametrize(
    ("keep", "code"),
    [
        (["--keep-at", "1:5", "--keep-selection-pattern", "volume"], "selection-pattern-mismatch"),
        (["--keep-selection-pattern", r"def (volume)\("], "pattern-not-found"),
        (["--keep-at", "5:5"], "not-a-module-function"),
    ],
)  # fmt: skip
def test_a_wrong_function_to_keep_is_refused(tmp_path, capsys, keep, code):
    assert replace_size(tmp_path, *keep) == (cli.EXIT_REFUSED, SHAPES)
    assert f"[{code}]" in capsys.readouterr().err


@pytest.mark.parametrize(
    "keep", [[], ["--keep-file", "app.py"], ["--keep", "area", "--keep-at", "1:5"]]
)
def test_the_function_to_keep_is_given_once(tmp_path, keep):
    assert replace_size(tmp_path, *keep) == (cli.EXIT_ERROR, SHAPES)


def test_the_file_can_mark_both_functions(tmp_path):
    marked = SHAPES.replace("area(a, b):", "area(a, b):  # keep: |area")
    marked = marked.replace("size(a, b):", "size(a, b):  # |size")
    result = refactor(tmp_path, marked, "replace-duplicate-function")
    assert result == (cli.EXIT_SUCCESS, SHAPES_AFTER)


@pytest.mark.parametrize(
    "also", [["--also", "6:16-6:17"], ["--also-selection-pattern", "x - (7)"]]
)
def test_the_command_line_gives_additional_occurrences(tmp_path, also):
    command = ["extract-constant", "--file", "app.py", "--range", "2:12-2:13"]
    result = refactor(tmp_path, RATES, *command, "--new-name", "RATE", *also)
    assert result == (cli.EXIT_SUCCESS, RATES_AFTER)


def run_actions(program, *requests):
    workspace = Workspace.from_texts("/project", {"app.py": program})
    text = "\n".join(json.dumps(request) for request in requests)
    result = run_actions_together(
        parse_actions(text, workspace), workspace, allow_experimental=True
    )
    return result.status, workspace.apply_edits(result.edits).get("app.py")


def request(refactoring, pattern, **options):
    location = {"file": "app.py", "selectionPattern": pattern}
    return {"refactoring": refactoring, "location": location, "options": options}


@pytest.mark.parametrize(
    "keep",
    [
        {"selectionPattern": r"def (area)\("},
        {"file": "app.py", "start": {"line": 1, "column": 5}},
        {"start": {"line": 1, "column": 5}, "selectionPattern": "area"},
    ],
)
def test_a_request_gives_the_function_to_keep(keep):
    replacing = request("replace-duplicate-function", r"def (size)\(", keep=keep)
    assert run_actions(SHAPES, replacing) == ("success", SHAPES_AFTER)


def test_a_request_gives_additional_occurrences():
    extracting = request(
        "extract-constant",
        "return (7)\n",
        newName="RATE",
        additionalOccurrences=[{"selectionPattern": "x - (7)"}],
    )
    assert run_actions(RATES, extracting) == ("success", RATES_AFTER)


def test_the_locations_of_a_batch_are_those_in_the_files_before_it():
    """The first action adds lines above both functions and renames the one to keep."""
    program = SHAPES.replace(
        "x = size(2, 3)", "x = size(2, 3)\n\n\ndef f():\n    return 7"
    )
    status, text = run_actions(
        program,
        request("extract-constant", "return (7)", newName="RATE"),
        request("rename", r"def (area)\(", newName="surface"),
        request(
            "replace-duplicate-function",
            r"def (size)\(",
            keep={"selectionPattern": r"def (area)\("},
        ),
    )
    assert status == "success"
    assert "x = surface(2, 3)" in text
    assert "size" not in text


def test_the_same_occurrence_given_twice_is_refused():
    extracting = request(
        "extract-constant",
        "return (7)\n",
        newName="RATE",
        additionalOccurrences=[{"selectionPattern": "return (7)\n"}],
    )
    assert run_actions(RATES, extracting)[0] == "refused"


def test_the_commit_message_names_the_function_to_keep(tmp_path, capsys):
    replace_size(tmp_path, "--keep-at", "1:5", "--commit-message")
    assert "Replace Duplicate `size` with `area`" in capsys.readouterr().out
