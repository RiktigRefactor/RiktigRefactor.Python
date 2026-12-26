"""A caller of the library has Python's own recursion limit, which the command line raises (see cli.py)."""

from __future__ import annotations

import json
import sys
import textwrap

import pytest
from test_batch_refactorings import request

from riktigrefactor import syntax_trees
from riktigrefactor.batch import parse_actions, run_actions_together
from riktigrefactor.protocol import (
    Location,
    Position,
    RefusalCodes,
    RefusalError,
    Success,
)
from riktigrefactor.refactorings import REFACTORINGS_BY_NAME
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import Workspace

FUNCTION_WITH_MANY_ELIF_CLAUSES = (
    "\n\ndef pick(number):\n"
    "    if number == 0:\n"
    "        return 0\n"
    + "".join(
        f"    elif number == {value}:\n        return {value}\n"
        for value in range(1, 400)
    )
)
PROGRAM_AND_POSITION = {
    "introduce-guard-clause": (
        """\
        def guard(log, a):
            if a:
                log.append(1)
        """,
        Position(2, 5),
    ),
    "split-and-condition": (
        """\
        def split(log, a, b):
            if a and b:
                log.append(1)
        """,
        Position(2, 5),
    ),
    "join-nested-ifs": (
        """\
        def join(log, a, b):
            if a:
                if b:
                    log.append(1)
        """,
        Position(2, 5),
    ),
    "consolidate-duplicate-conditional-fragments": (
        """\
        def consolidate(log, a):
            if a:
                log.append(1)
                log.append(3)
            else:
                log.append(2)
                log.append(3)
        """,
        Position(2, 5),
    ),
    "move-statement-into-branches": (
        """\
        def move(log, a):
            if a:
                log.append(1)
            else:
                log.append(2)
            log.append(3)
        """,
        Position(6, 5),
    ),
}


def workspace_unless_refused(function: str) -> Workspace | None:
    """None when making the workspace refuses: before Python 3.9, the tool changes the syntax tree of the parser, which
    recurses.
    """
    text = textwrap.dedent(function) + FUNCTION_WITH_MANY_ELIF_CLAUSES
    try:
        return Workspace.from_texts("/project", {"main.py": text})
    except RefusalError as refusal:
        assert refusal.code == RefusalCodes.NESTED_TOO_DEEPLY
        assert sys.version_info < (3, 9)
        return None


@pytest.mark.parametrize("name", PROGRAM_AND_POSITION)
def test_works_or_refuses(name):
    function, position = PROGRAM_AND_POSITION[name]
    refactoring = REFACTORINGS_BY_NAME[name]
    location = Location("main.py", position, position)
    workspace = workspace_unless_refused(function)
    if workspace is None:
        return

    result = refactoring.run(
        refactoring.request_from_protocol(location, {"experimental": True}), workspace
    )

    if not isinstance(result, Success):
        assert [reason.code for reason in result.reasons] == [
            RefusalCodes.NESTED_TOO_DEEPLY
        ]


def test_a_batch_works_or_refuses():
    function, position = PROGRAM_AND_POSITION["split-and-condition"]
    actions = parse_actions(
        "\n".join(
            [
                json.dumps(request("rename", (1, 5), newName="renamed")),
                json.dumps(
                    request("split-and-condition", (position.line, position.column))
                ),
            ]
        )
    )

    workspace = workspace_unless_refused(function)
    if workspace is None:
        return

    result = run_actions_together(
        actions, workspace, best_effort=True, allow_experimental=True
    )

    reasons = [
        reason.code
        for action in result.actions
        if not isinstance(action.result, Success)
        for reason in action.result.reasons
    ]
    assert set(reasons) <= {RefusalCodes.NESTED_TOO_DEEPLY}


def raise_recursion_error(*arguments, **options):
    raise RecursionError("maximum recursion depth exceeded")


def test_a_workspace_with_a_file_that_is_nested_too_deeply_to_parse_is_refused(
    monkeypatch,
):
    """Before Python 3.9, the tool changes the syntax tree of the parser, which recurses."""
    monkeypatch.setattr(syntax_trees, "parse", raise_recursion_error)

    with pytest.raises(RefusalError) as refusal:
        Workspace.from_texts("/project", {"main.py": "x = 1\n"})

    assert refusal.value.code == RefusalCodes.NESTED_TOO_DEEPLY


def test_a_file_in_a_build_directory_that_is_nested_too_deeply_is_not_left_out(
    tmp_path, monkeypatch
):
    """Other such files that do not parse are skipped, because the program cannot import them; it can import this one."""
    (tmp_path / "main.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "deep.py").write_text("import main\n", encoding="utf-8")
    parse = syntax_trees.parse

    def parse_all_but_the_deep_file(text, **options):
        if options.get("filename") == "build/deep.py":
            raise_recursion_error()
        return parse(text, **options)

    monkeypatch.setattr(syntax_trees, "parse", parse_all_but_the_deep_file)

    with pytest.raises(RefusalError) as refusal:
        Workspace.load(tmp_path)

    assert refusal.value.code == RefusalCodes.NESTED_TOO_DEEPLY


def test_a_deeply_nested_script_without_a_suffix_is_searched_for_names(tmp_path):
    """Before Python 3.9, the tool changes the syntax tree of the parser, which recurses."""
    (tmp_path / "lib.py").write_text("def pick():\n    return 1\n", encoding="utf-8")
    (tmp_path / "tool").write_text(
        "import lib\n" + FUNCTION_WITH_MANY_ELIF_CLAUSES * 2 + "lib.pick()\n",
        encoding="utf-8",
    )
    rename = REFACTORINGS_BY_NAME["rename"]
    at_the_function = Location("lib.py", Position(1, 5), Position(1, 5))

    result = rename.run(
        rename.request_from_protocol(at_the_function, {"newName": "choose"}),
        Workspace.load(tmp_path),
    )

    assert [reason.code for reason in result.reasons] == ["dynamic-access-possible"]


def test_a_result_that_is_nested_too_deeply_is_not_reported_as_a_bug_of_the_tool(
    monkeypatch,
):
    workspace = Workspace.from_texts("/project", {"main.py": "x = 1\n"})
    monkeypatch.setattr(syntax_trees, "parse", raise_recursion_error)

    with pytest.raises(RefusalError) as refusal:
        verify_edits(workspace, [workspace.edit("main.py", 0, 1, "y")])

    assert refusal.value.code == RefusalCodes.NESTED_TOO_DEEPLY
