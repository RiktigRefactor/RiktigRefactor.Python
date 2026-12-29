"""Every interface runs an experimental refactoring only when the caller opts in."""

import json

import pytest

from riktigrefactor import cli
from riktigrefactor.batch import parse_actions, run_actions_together
from riktigrefactor.protocol import Location, Position, RequestMistakeError
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.refactorings import REFACTORINGS, REFACTORINGS_BY_NAME
from riktigrefactor.workspace import Workspace

PROGRAM = "def f(a, b):\n    return a * b + 1\n"
EXTRACTED = "def f(a, b):\n    product = a * b\n    return product + 1\n"


@pytest.fixture
def project(tmp_path):
    (tmp_path / "app.py").write_bytes(PROGRAM.encode())
    return tmp_path


def extract_variable(project, *extra_arguments):
    arguments = [
        "extract-variable",
        "--workspace",
        str(project),
        "--file",
        "app.py",
        "--range",
        "2:12-2:17",
    ]
    return cli.main([*arguments, "--new-name", "product", "--apply", *extra_arguments])


def test_a_new_refactoring_is_experimental_unless_it_says_otherwise():
    new = RefactoringDescriptor(
        "new", "do something", AtCursor(), object, lambda request, workspace: None
    )
    assert new.is_experimental


def test_only_the_four_hardened_refactorings_are_not_experimental():
    stable = {
        refactoring.name
        for refactoring in REFACTORINGS
        if not refactoring.is_experimental
    }
    assert stable == {"rename", "extract-iife", "move-static-member", "extract-method"}


@pytest.mark.parametrize("refactoring", REFACTORINGS, ids=lambda r: r.name)
def test_the_library_refuses_an_experimental_refactoring_without_the_option(
    refactoring,
):
    start = Position(9, 9)  # not in the file, which only an accepted request finds out
    names = (
        "newName",
        "newText",
        "receiver",
        "target",
        "typeName",
        "keepName",
        "condition",
        "type",
    )
    options = {**dict.fromkeys(names, "x"), "parameters": ["a"], "allOccurrences": True}
    workspace = Workspace.from_texts("/project", {"app.py": PROGRAM})

    def codes(more_options):
        request = refactoring.request_from_protocol(
            Location("app.py", start, start), {**options, **more_options}
        )
        try:
            result = refactoring.run(request, workspace)
        except RequestMistakeError:
            return ["position outside the file"]
        return [reason.code for reason in result.reasons]

    opted_in = codes({"experimental": True})
    assert "experimental-refactoring" not in opted_in
    assert codes({"experimental": False}) == codes({})
    if refactoring.is_experimental:
        assert codes({}) == ["experimental-refactoring"]
    else:
        assert codes({}) == opted_in


def test_the_option_is_true_or_false():
    with pytest.raises(ValueError, match="experimental"):
        REFACTORINGS_BY_NAME["rename"].request_from_protocol(
            Location("app.py", Position(1, 5), Position(1, 5)),
            {"newName": "g", "experimental": "yes"},
        )


def test_the_refusal_comes_before_the_workspace_is_read(project, capsys):
    (project / "app.py").write_text("def f(:\n")
    assert extract_variable(project) == cli.EXIT_REFUSED
    assert "refused [experimental-refactoring]" in capsys.readouterr().err


def test_the_request_as_json_has_the_option():
    refactoring = REFACTORINGS_BY_NAME["remove-unused-import"]
    location = Location("app.py", Position(1, 5), Position(1, 5))
    options = {"exclude": ["build"], "experimental": True}
    request = refactoring.request_from_protocol(location, options)
    assert request.to_json("/project")["options"] == options


def test_the_command_line_refuses_an_experimental_refactoring(project, capsys):
    assert extract_variable(project) == cli.EXIT_REFUSED
    errors = capsys.readouterr().err
    assert "refused [experimental-refactoring]" in errors
    assert "--experimental" in errors
    assert (project / "app.py").read_text() == PROGRAM


def test_the_refusal_has_a_json_form(project, capsys):
    assert extract_variable(project, "--json") == cli.EXIT_REFUSED
    printed = json.loads(capsys.readouterr().out)
    assert printed["status"] == "refused"
    assert printed["workspaceRoot"] == str(project.resolve())
    assert [reason["code"] for reason in printed["reasons"]] == [
        "experimental-refactoring"
    ]
    assert "--experimental" in printed["reasons"][0]["suggestion"]


def test_the_experimental_flag_runs_it(project):
    assert extract_variable(project, "--experimental") == cli.EXIT_SUCCESS
    assert (project / "app.py").read_text() == EXTRACTED


def batch_actions():
    location = {
        "file": "app.py",
        "start": {"line": 2, "column": 12},
        "end": {"line": 2, "column": 17},
    }
    extract = {
        "refactoring": "extract-variable",
        "location": location,
        "options": {"newName": "product"},
    }
    position = {"line": 1, "column": 5}
    rename = {
        "refactoring": "rename",
        "location": {"file": "app.py", "start": position},
        "options": {"newName": "g"},
    }
    return json.dumps(extract) + "\n" + json.dumps(rename)


def test_a_batch_refuses_only_its_experimental_actions():
    result = run_actions_together(
        parse_actions(batch_actions()),
        Workspace.from_texts("/project", {"app.py": PROGRAM}),
        best_effort=True,
    )
    extraction, rename = (action.result for action in result.actions)
    assert extraction.reasons[0].code == "experimental-refactoring"
    assert extraction.reasons[0].location.start.line == 2
    assert rename.status == "success"


def test_an_action_of_a_batch_can_opt_in_by_itself():
    lines = batch_actions().replace(
        '"newName": "product"', '"newName": "product", "experimental": true'
    )
    result = run_actions_together(
        parse_actions(lines), Workspace.from_texts("/project", {"app.py": PROGRAM})
    )
    assert result.status == "success"


@pytest.mark.parametrize("opts_in", [False, True])
def test_a_batch_action_without_the_option_is_refused_before_its_pattern(opts_in):
    action = {
        "refactoring": "extract-variable",
        "location": {"file": "app.py", "selectionPattern": "(nowhere)"},
        "options": {"newName": "product", "experimental": opts_in},
    }
    workspace = Workspace.from_texts("/project", {"app.py": PROGRAM})
    result = run_actions_together(
        parse_actions(json.dumps(action), workspace), workspace
    )
    [reason] = result.actions[0].result.reasons
    expected = "pattern-not-found" if opts_in else "experimental-refactoring"
    assert reason.code == expected


@pytest.mark.usefixtures("batch_switched_on")
def test_the_experimental_flag_of_batch_runs_them(project):
    actions = project / "actions.jsonl"
    actions.write_text(batch_actions(), encoding="utf-8")
    arguments = ["batch", "--workspace", str(project), str(actions), "--apply"]
    assert cli.main(arguments) == cli.EXIT_REFUSED
    assert (project / "app.py").read_text() == PROGRAM
    assert cli.main([*arguments, "--experimental"]) == cli.EXIT_SUCCESS
    assert (project / "app.py").read_text() == EXTRACTED.replace("def f", "def g")


def test_help_marks_the_experimental_refactorings(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    printed = capsys.readouterr().out
    assert printed.count("[experimental]") == sum(
        refactoring.is_experimental for refactoring in REFACTORINGS
    )
