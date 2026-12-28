"""Results that warn that something may break (the specification's commit-message-generation.md): their commit messages
start with `! r` and name the warnings. `visible-outside-workspace` alone keeps `. r`, and is named after the usual line.
"""

import ast
import json
from pathlib import Path

from inline_approval import verify_inline
from running_python import save_the_running_version_for
from test_batch import commit_of, rename
from test_commit import git, last_commit_message
from test_mcp import call, result_of

from riktigrefactor import cli
from riktigrefactor.version import VERSION
from riktigrefactor.warning_kinds import KIND_OF_WARNING

SOURCE = Path(__file__).resolve().parents[1] / "src" / "riktigrefactor"

PUBLIC_FUNCTION = """\
def total():
    count = 1
    return count


assert total() == 1
"""


def commit_message_of_a_rename(
    directory: Path, capsys, program: str, at: str, *flags: str, file="order.py"
) -> str:
    (directory / file).write_bytes(program.encode())
    cli.main(
        [
            "rename",
            *("--workspace", str(directory), "--file", str(directory / file)),
            *("--at", at, "--new-name", "changed", "--commit-message"),
            *flags,
        ]
    )
    printed = capsys.readouterr().out
    return printed[printed.index(" r Rename ") - 1 :].replace(VERSION, "VERSION")


def test_visible_outside_workspace_alone_keeps_the_proven_prefix_and_is_named(
    tmp_path, capsys
):
    """
    . r Rename `total` -> `changed`

    Behavior-preserving Rename across 1 file(s) (2 edit(s)).
    Code outside the workspace may be affected: warned visible-outside-workspace.

    Refactor: rename python order.py:1:5 {"newName":"changed"}
    Refactor-Tool: riktig-py VERSION
    """
    verify_inline(commit_message_of_a_rename(tmp_path, capsys, PUBLIC_FUNCTION, "1:5"))


def test_the_codes_are_named_once_each_in_alphabetical_order(tmp_path, capsys):
    """
    ! r Rename `test_total` -> `changed`

    Rename across 1 file(s) (1 edit(s)).
    Behavior may change: warned framework-may-use, visible-outside-workspace.

    Refactor: rename python test_order.py:1:5 {"newName":"changed"}
    Refactor-Tool: riktig-py VERSION
    """
    program = "def test_total():\n    pass\n"
    verify_inline(
        commit_message_of_a_rename(
            tmp_path, capsys, program, "1:5", file="test_order.py"
        )
    )


def test_one_line_names_the_allow_option_relied_on_and_the_warnings(tmp_path, capsys):
    """
    ! r Rename `value` -> `changed`

    Rename across 1 file(s) (1 edit(s)).
    Behavior may change: relied on allowDynamicAccess; warned dynamic-access, visible-outside-workspace.

    Refactor: rename python order.py:1:1 {"allowDynamicAccess":true,"newName":"changed"}
    Refactor-Tool: riktig-py VERSION
    """
    program = "value = 1\nname = str()\nprint(globals().get(name))\n"
    verify_inline(
        commit_message_of_a_rename(
            tmp_path, capsys, program, "1:1", "--allow-dynamic-access"
        )
    )


def test_a_warning_about_something_else_keeps_the_proven_prefix(tmp_path, capsys):
    (tmp_path / "order.py").write_bytes(
        b"def total():\n    count = (  # one\n        1)\n    return count\n\n\nassert total() == 1\n"
    )
    cli.main(
        [
            "inline-variable",
            *("--workspace", str(tmp_path), "--file", str(tmp_path / "order.py")),
            *("--at", "4:12", "--commit-message", "--json", "--experimental"),
        ]
    )
    result = json.loads(capsys.readouterr().out)

    assert [warning["code"] for warning in result["warnings"]] == ["comment-lost"]
    assert result["commit"]["subject"].startswith(". r ")
    assert result["commit"]["body"].startswith("Behavior-preserving ")


def test_the_json_result_names_the_warning(tmp_path, capsys):
    (tmp_path / "order.py").write_bytes(PUBLIC_FUNCTION.encode())
    cli.main(
        [
            "rename",
            *("--workspace", str(tmp_path), "--file", str(tmp_path / "order.py")),
            *("--at", "1:5", "--new-name", "changed", "--commit-message", "--json"),
        ]
    )

    commit = json.loads(capsys.readouterr().out)["commit"]

    assert commit["subject"] == ". r Rename `total` -> `changed`"
    assert commit["body"].endswith(
        "\nCode outside the workspace may be affected: warned visible-outside-workspace."
    )


def test_commit_uses_the_risky_prefix_and_names_the_code_outside_too(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "Test")
    git(tmp_path, "config", "user.email", "test@example.com")
    program = b"def test_total():\n    pass\n"
    (tmp_path / "test_order.py").write_bytes(program)
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "first")

    code = cli.main(
        [
            "rename",
            *("--workspace", str(tmp_path), "--file", str(tmp_path / "test_order.py")),
            *("--at", "1:5", "--new-name", "changed", "--commit"),
        ]
    )

    assert code == cli.EXIT_SUCCESS
    message = last_commit_message(tmp_path)
    assert message.startswith("! r Rename `test_total` -> `changed`\n")
    assert (
        "Behavior may change: warned framework-may-use, visible-outside-workspace."
        in message
    )


def test_one_warned_action_is_enough_for_a_batch():
    """
    ! r 2 refactorings: Rename
    Rename across 1 file(s) (3 edit(s)).
    Behavior may change: relied on allowDynamicAccess; warned dynamic-access, visible-outside-workspace.
    """
    program = (
        "value = 1\nname = str()\nprint(globals().get(name))\n"
        "\n\ndef f():\n    count = 1\n    return count\n"
    )
    risky = rename(1, 1, "changed")
    risky["options"]["allowDynamicAccess"] = True
    commit = commit_of([risky, rename(7, 5, "n")], text=program)

    verify_inline(f"{commit['subject']}\n{commit['body']}")


def test_a_batch_that_only_warns_of_code_outside_keeps_the_proven_prefix():
    """
    . r 2 refactorings: Rename
    Behavior-preserving Rename across 1 file(s) (4 edit(s)).
    Code outside the workspace may be affected: warned visible-outside-workspace.
    """
    commit = commit_of([rename(2, 5, "n"), rename(1, 5, "area")], text=PUBLIC_FUNCTION)

    verify_inline(f"{commit['subject']}\n{commit['body']}")


def test_a_batch_without_such_a_warning_keeps_the_proven_prefix():
    commit = commit_of([rename(2, 5, "n")], text=PUBLIC_FUNCTION)

    assert commit["subject"] == ". r Rename `total.count` -> `total.n`"
    assert commit["body"].startswith("Behavior-preserving ")


def test_an_mcp_result_names_the_warning(tmp_path):
    (tmp_path / "main.py").write_bytes(PUBLIC_FUNCTION.encode())
    save_the_running_version_for(tmp_path)
    arguments = {
        "workspace": str(tmp_path),
        "location": {"file": "main.py", "selectionPattern": r"def (total)"},
        "options": {"newName": "changed"},
    }

    commit = result_of(call(1, "rename", arguments))["structuredContent"]["commit"]

    assert commit["subject"] == ". r Rename `total` -> `changed`"
    assert (
        "Code outside the workspace may be affected: warned visible-outside-workspace."
        in commit["body"]
    )


def warning_codes_in_the_source():
    """The first argument of every `RefactoringWarning(...)`: a literal code, or the name of a `..._WARNING` constant."""
    trees = [
        ast.parse(path.read_text(encoding="utf-8")) for path in SOURCE.glob("*.py")
    ]
    nodes = [node for tree in trees for node in ast.walk(tree)]
    constants = {
        target.id: ast.literal_eval(node.value)
        for node in nodes
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
        and target.id.endswith("_WARNING")
        and target.id
        != "KIND_OF_WARNING"  # has no annotation in the copy for Python 3.6
    }
    codes = set(constants.values())
    for node in nodes:
        if (
            isinstance(node, ast.Call)
            and getattr(node.func, "id", None) == "RefactoringWarning"
        ):
            code = node.args[0]
            if isinstance(code, ast.Name):
                assert code.id in constants, (
                    f"name a warning code ..._WARNING: {code.id}"
                )
            else:
                codes.add(ast.literal_eval(code))
    return codes


def test_every_warning_code_is_classified():
    codes = warning_codes_in_the_source()

    assert codes - set(KIND_OF_WARNING) == set(), "classify these"
    assert set(KIND_OF_WARNING) - codes == set(), "no code gives these"
