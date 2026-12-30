"""`--commit-message` and `--commit` (the specification's commit-message-generation.md)."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import test_cases
from inline_approval import verify_inline
from running_python import NAME_OF_RUNNING_VERSION

from riktigrefactor import cli, extract_object_from_arguments
from riktigrefactor.batch import parse_actions, run_actions_together
from riktigrefactor.commit_message import commit_message, title_of
from riktigrefactor.protocol import Success
from riktigrefactor.refactorings import REFACTORINGS
from riktigrefactor.version import VERSION
from riktigrefactor.workspace import Workspace

ORDER = (
    "class Order:\n"
    "    def total(self):\n"
    "        count = 1  # |count\n"
    "        return count\n"
    "\n"
    "\n"
    "assert Order().total() == 1\n"
)


def git(repository: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments],  # noqa: S607
        cwd=repository,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


@pytest.fixture
def repository(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "symbolic-ref", "HEAD", "refs/heads/main")
    git(tmp_path, "config", "user.name", "Test")
    git(tmp_path, "config", "user.email", "test@example.com")
    (tmp_path / "order.py").write_bytes(ORDER.encode())
    (tmp_path / "other.py").write_bytes(b"other = 1\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "first")
    return tmp_path


def rename_count_to_n(repository: Path, *flags: str) -> int:
    return cli.main(
        ["rename", "--workspace", str(repository), "--new-name", "n", *flags]
    )


def last_commit_message(repository: Path) -> str:
    return git(repository, "log", "-1", "--format=%B").rstrip("\n")


def committed_files(repository: Path) -> str:
    return git(repository, "show", "--name-only", "--format=", "HEAD").strip()


def test_commit_message_is_printed_after_the_diff(repository, capsys):
    """
    . r Rename `Order.total.count` -> `Order.total.n`

    Behavior-preserving Rename across 1 file(s) (2 edit(s)).

    Refactor: rename python order.py:3:9 {"newName":"n"}
    Refactor-Tool: riktig-py VERSION
    """
    rename_count_to_n(repository, "--commit-message")
    printed = capsys.readouterr().out
    verify_inline(printed[printed.index(". r ") :].replace(VERSION, "VERSION"))


def test_commit_message_works_where_only_the_package_files_are_installed(
    repository, tmp_path_factory
):
    """npm installs the source files without the metadata that pip writes."""
    installed = tmp_path_factory.mktemp("installed")
    shutil.copytree(
        str(Path(cli.__file__).parent),
        str(installed / "riktigrefactor"),
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    without_the_current_directory = ["-P"] if sys.version_info >= (3, 11) else []
    python = ["--python", NAME_OF_RUNNING_VERSION]
    command = [
        *(sys.executable, "-S", *without_the_current_directory),
        *("-m", "riktigrefactor", "rename"),
    ]
    result = subprocess.run(
        [*command, "--new-name", "n", "--commit-message", *python],
        cwd=repository,
        env={**os.environ, "PYTHONPATH": str(installed)},
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    assert result.returncode == cli.EXIT_SUCCESS, result.stderr
    assert f"Refactor-Tool: riktig-py {VERSION}" in result.stdout


OPEN_CLASS = (
    "class C:\n    def __init__(self):\n        self.x = 1  # |x\n\n\nclasses = [C]\n"
)


def printed_commit_message(capsys) -> str:
    printed = capsys.readouterr().out
    return printed[printed.index(" r Rename ") - 1 :].replace(VERSION, "VERSION")


def test_a_result_that_relies_on_an_allow_option_says_that_behavior_may_change(
    tmp_path, capsys
):
    """
    ! r Rename `C.x` -> `C.n`

    Rename across 1 file(s) (1 edit(s)).
    Behavior may change: relied on allowOpenClass; warned open-class, visible-outside-workspace.

    Refactor: rename python order.py:3:14 {"allowOpenClass":true,"newName":"n"}
    Refactor-Tool: riktig-py VERSION
    """
    (tmp_path / "order.py").write_bytes(OPEN_CLASS.encode())
    rename_count_to_n(tmp_path, "--allow-open-class", "--commit-message")
    verify_inline(printed_commit_message(capsys))


def test_only_the_options_that_were_needed_are_named(tmp_path, capsys):
    (tmp_path / "order.py").write_bytes(OPEN_CLASS.encode())
    rename_count_to_n(
        tmp_path, "--allow-open-class", "--allow-dynamic-access", "--commit-message"
    )
    assert "relied on allowOpenClass; warned" in printed_commit_message(capsys)


def test_an_allow_option_that_was_not_needed_keeps_the_proven_prefix(
    repository, capsys
):
    rename_count_to_n(repository, "--allow-dynamic-access", "--commit-message")
    message = printed_commit_message(capsys)
    assert message.startswith(". r Rename")
    assert "Behavior-preserving Rename" in message


def test_the_json_result_has_the_commit_object(repository, capsys):
    rename_count_to_n(repository, "--commit-message", "--json")
    commit = json.loads(capsys.readouterr().out)["commit"]
    assert sorted(commit) == ["body", "subject", "trailer"]
    assert commit["subject"] == ". r Rename `Order.total.count` -> `Order.total.n`"


def test_commit_commits_only_the_edited_file_with_the_message(repository):
    (repository / "staged.txt").write_text("x", encoding="utf-8")
    git(repository, "add", "staged.txt")
    (repository / "unrelated.txt").write_text("x", encoding="utf-8")

    code = rename_count_to_n(repository, "--commit")

    assert code == cli.EXIT_SUCCESS
    assert committed_files(repository) == "order.py"
    assert last_commit_message(repository).splitlines()[0] == (
        ". r Rename `Order.total.count` -> `Order.total.n`"
    )
    assert "Refactor-Tool: riktig-py" in last_commit_message(repository)
    assert (
        git(repository, "status", "--porcelain") == "A  staged.txt\n?? unrelated.txt\n"
    )


def test_commit_is_refused_when_an_edited_file_has_uncommitted_changes(
    repository, capsys
):
    dirty = ORDER + "# dirty\n"
    (repository / "order.py").write_bytes(dirty.encode())

    code = rename_count_to_n(repository, "--commit")

    assert code == cli.EXIT_REFUSED
    assert "refused [uncommitted-changes]" in capsys.readouterr().err
    assert (repository / "order.py").read_text(encoding="utf-8") == dirty
    assert git(repository, "log", "--format=%s") == "first\n"


def change(repository: Path) -> None:
    (repository / "other.py").write_bytes(b"other = 2\n")


def change_and_stage(repository: Path) -> None:
    change(repository)
    git(repository, "add", "other.py")


def delete(repository: Path) -> None:
    (repository / "other.py").unlink()


def rename_to_a_text_file(repository: Path) -> None:
    git(repository, "mv", "other.py", "other.txt")


def add_a_source_file(repository: Path) -> None:
    (repository / "new.py").write_bytes(b"new = 1\n")


def add_a_build_file(repository: Path) -> None:
    (repository / "pyproject.toml").write_bytes(b"[project]\n")


def add_a_stub(repository: Path) -> None:
    (repository / "other.pyi").write_bytes(b"other: int\n")


def add_a_script_without_a_suffix(repository: Path) -> None:
    (repository / "report").write_bytes(b"#!/usr/bin/env python3\nimport order\n")


def remove_the_doctest_of_a_text_file(repository: Path) -> None:
    (repository / "usage.txt").write_bytes(b">>> import order\n")
    git(repository, "add", ".")
    git(repository, "commit", "-q", "-m", "usage")
    (repository / "usage.txt").write_bytes(b"Nothing.\n")


@pytest.mark.parametrize(
    "change_another_file",
    [
        change,
        change_and_stage,
        delete,
        rename_to_a_text_file,
        add_a_source_file,
        add_a_build_file,
        add_a_stub,
        add_a_script_without_a_suffix,
        remove_the_doctest_of_a_text_file,
    ],
)
def test_commit_is_refused_when_another_source_or_build_file_is_not_committed(
    repository, capsys, change_another_file
):
    change_another_file(repository)
    commits = git(repository, "log", "--format=%s")

    code = rename_count_to_n(repository, "--commit")

    assert code == cli.EXIT_REFUSED
    assert "refused [uncommitted-changes]" in capsys.readouterr().err
    assert (repository / "order.py").read_text(encoding="utf-8") == ORDER
    assert git(repository, "log", "--format=%s") == commits


def test_files_that_git_ignores_or_the_workspace_does_not_read_do_not_stop_a_commit(
    repository,
):
    (repository / ".gitignore").write_text("generated.py\n", encoding="utf-8")
    git(repository, "add", ".gitignore")
    git(repository, "commit", "-q", "-m", "ignore")
    (repository / "generated.py").write_bytes(b"generated = 1\n")
    (repository / ".hidden").mkdir()
    (repository / ".hidden" / "tool.py").write_bytes(b"tool = 1\n")

    assert rename_count_to_n(repository, "--commit") == cli.EXIT_SUCCESS


def test_commit_is_refused_when_git_ignores_the_edited_file(repository, capsys):
    git(repository, "rm", "-q", "--cached", "order.py")
    (repository / ".gitignore").write_text("order.py\n", encoding="utf-8")
    git(repository, "add", ".gitignore")
    git(repository, "commit", "-q", "-m", "ignore")

    assert rename_count_to_n(repository, "--commit") == cli.EXIT_REFUSED
    assert "refused [uncommitted-changes]" in capsys.readouterr().err


def test_commit_is_refused_outside_a_git_repository(tmp_path, capsys):
    (tmp_path / "order.py").write_bytes(ORDER.encode())

    code = rename_count_to_n(tmp_path, "--commit")

    assert code == cli.EXIT_REFUSED
    assert "refused [not-a-git-repository]" in capsys.readouterr().err
    assert (tmp_path / "order.py").read_text(encoding="utf-8") == ORDER


@pytest.mark.usefixtures("batch_switched_on")
def test_commit_is_refused_with_batch(repository, capsys):
    (repository / "actions.jsonl").write_text("", encoding="utf-8")

    code = cli.main(
        ["batch", "--workspace", str(repository), "actions.jsonl", "--commit"]
    )

    assert code == cli.EXIT_REFUSED
    assert "refused [commit-unsupported-for-batch]" in capsys.readouterr().err


def add_failing_pre_commit_hook(repository: Path, script: str) -> None:
    hook = repository / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_bytes(f"#!/bin/sh\n{script} >&2\nexit 1\n".encode())
    hook.chmod(0o755)


def test_hook_output_that_is_not_utf_8_is_still_a_failed_commit(repository, capsys):
    add_failing_pre_commit_hook(repository, r"printf 'caf\351'")

    code = rename_count_to_n(repository, "--commit", "--json")

    result = json.loads(capsys.readouterr().out)
    assert code == 3
    assert "caf\ufffd" in result["warnings"][0]["message"]


def test_the_trailer_that_git_gets_has_non_ascii_letters_as_utf_8(repository):
    cli.main(
        ["rename", "--workspace", str(repository), "--new-name", "zähler", "--commit"]
    )

    committed = subprocess.run(
        ["git", "log", "-1", "--format=%B"],  # noqa: S607
        cwd=repository,
        capture_output=True,
        check=True,
    ).stdout
    trailer = 'Refactor: rename python order.py:3:9 {"newName":"zähler"}'
    assert trailer.encode("utf-8") in committed.splitlines()


def test_a_failing_hook_leaves_the_edits_applied_and_warns(repository, capsys):
    add_failing_pre_commit_hook(repository, "echo hook says no")

    code = rename_count_to_n(repository, "--commit", "--json")

    result = json.loads(capsys.readouterr().out)
    assert code == 3
    assert result["status"] == "success"
    assert [warning["code"] for warning in result["warnings"]] == ["commit-failed"]
    assert "hook says no" in result["warnings"][0]["message"]
    assert "count" not in (repository / "order.py").read_text(encoding="utf-8")
    assert git(repository, "log", "--format=%s") == "first\n"


def first_successful_case(refactoring_name: str) -> Path:
    directory = test_cases.CASES_ROOT / refactoring_name
    return next(
        case.parent
        for case in sorted(directory.glob("*/*/case.json"))
        if "refuse" not in json.loads(case.read_text(encoding="utf-8"))
    )


def subject_of_first_case(refactoring_name: str, tmp_path: Path) -> str:
    case = first_successful_case(refactoring_name)
    metadata = json.loads((case / "case.json").read_text(encoding="utf-8"))
    files, selection_file, selection = test_cases.strip_markers_from_files(
        test_cases.read_tree(case / "input"), metadata.get("selectionPattern")
    )
    _, labeled = test_cases.strip_all_markers_from_files(
        test_cases.read_tree(case / "input")
    )
    test_cases.write_tree(tmp_path, files)
    workspace = Workspace.load(tmp_path)
    refactoring = test_cases.REFACTORINGS[refactoring_name]
    request = refactoring.make_request(
        selection_file, selection, {**metadata.get("options", {}), **labeled}
    )
    result = refactoring.run(request, workspace)
    assert isinstance(result, Success)
    return commit_message(refactoring_name, request, workspace, result).subject


@pytest.mark.skipif(
    sys.version_info < (3, 7),
    reason="some of the first cases need Python 3.7",
)
def test_every_refactoring_has_a_subject(tmp_path, monkeypatch):
    """
    . r Rename `Game.p1points` -> `Game.player1_points`
    . r Move `run._double` to Module Level
    . r Inline Variable `base` in `compute`
    . r Split Variable `second` from `greet.name`
    . r Make Instance `total` on `order`
    . r Remove Dead Assignment `points` in `score`
    . r Return from Each Branch in `choose`
    . r Replace Parameter `factor` of `scaled` with Value
    . r Introduce Parameter `tax` of `total`
    ! r Remove Unused Returned Value `lead` of `endgame`
    . r Reorder Parameters of `total`
    . r Add Override Marker to `Rounded.total`
    . r Add Type Annotation to `copy`
    . r Change Type Annotations of `price` in `doubled`
    . r Unroll Loop
    . r Simplify Constant Condition in `check`
    . r Remove Unused Import `dumps`
    . r Introduce Guard Clause in `run`
    . r Split And-Condition in `check`
    . r Join Nested Ifs in `check`
    . r Consolidate Duplicate Conditional Fragments in `fill`
    . r Move Statement into Branches in `fill_cost`
    . r Chain Exclusive Ifs in `pick`
    . r Collapse Else-If in `cost`
    . r Expand Else-If in `text`
    . r Introduce Empty Conditional in `f`
    . r Remove Empty Conditional in `cost`
    . r Replace Condition with Known Value in `f`
    . r Replace Duplicate `size` with `area`
    ! r Move `total` to Module `pricing`
    . r Extract Object `QuoteLine` from Arguments of `quote`
    . r Inline Function `pair`
    . r Extract IIFE in `fetch_total`
    . r Extract Method `extracted` from `fetch_total`
    . r Extract Generator in `numbers`
    . r Extract Constant `LETTERS`
    . r Extract Variable `shared` in `pairs`
    . r Make Static `Order.total`
    . r Move `Order.LIMIT` -> `pricing.Pricing.LIMIT`
    . c Change Comment in `widest`
    . c Remove Comment in `main.py`
    """
    monkeypatch.setattr(extract_object_from_arguments, "PYTHON_HAS_DATACLASSES", True)
    subjects = [
        subject_of_first_case(refactoring.name, tmp_path / refactoring.name)
        for refactoring in REFACTORINGS
    ]
    verify_inline("\n".join(subjects))


@pytest.mark.parametrize(
    ("refactoring", "title"),
    [
        ("extract-iife", "Extract IIFE"),
        ("move-to-module-level", "Move to Module Level"),
        ("split-and-condition", "Split And-Condition"),
        ("join-nested-ifs", "Join Nested Ifs"),
        ("move-statement-into-branches", "Move Statement into Branches"),
        ("replace-parameter-with-value", "Replace Parameter with Value"),
        ("reorder-parameters", "Reorder Parameters"),
        ("extract-object-from-arguments", "Extract Object from Arguments"),
    ],
)
def test_the_body_names_the_refactoring_in_title_case(refactoring, title):
    assert title_of(refactoring) == title


SIZES = """\
def area(a, b):
    return a * b


def size(a, b):
    return a * b


x = size(2, 3)
"""


def test_the_trailer_has_each_flag_given_and_relative_files(tmp_path, capsys):
    app = tmp_path / "app.py"
    app.write_bytes(SIZES.encode())
    command = ["replace-duplicate-function", "--experimental", "--commit-message"]
    where = ["--workspace", str(tmp_path), "--file", str(app), "--at", "5:5"]

    keep = ["--keep-at", "1:5", "--keep-file", str(app)]
    cli.main([*command, *where, *keep, "--allow-caller-info-changes"])

    assert (
        "Refactor: replace-duplicate-function python app.py:5:5 "
        '{"allowCallerInfoChanges":true,"keep":{"end":{"column":5,"line":1},"file":"app.py","start":{"column":5,"line":1}}}'
    ) in capsys.readouterr().out.splitlines()


def test_the_trailer_of_a_batch_has_the_options_as_given_with_relative_files(tmp_path):
    (tmp_path / "app.py").write_bytes(SIZES.encode())
    app = str(tmp_path / "app.py")
    keep = {"file": app, "selectionPattern": r"def (area)\("}
    action = {
        "refactoring": "replace-duplicate-function",
        "location": {"file": app, "start": {"line": 5, "column": 5}},
        "options": {
            "keep": keep,
            "allowCallerInfoChanges": False,
            "experimental": True,
        },
    }
    workspace = Workspace.load(tmp_path)

    result = run_actions_together(
        parse_actions(json.dumps(action), workspace), workspace
    )

    assert result.commit.trailer.splitlines()[0] == (
        "Refactor: replace-duplicate-function python app.py:5:5 "
        r'{"allowCallerInfoChanges":false,"keep":{"file":"app.py","selectionPattern":"def (area)\\("}}'
    )
