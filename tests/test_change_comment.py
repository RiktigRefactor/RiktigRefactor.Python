import io
import json
import re
from pathlib import Path

import pytest
from inline_approval import verify_inline
from test_batch_refactorings import request, run_and_execute, statuses

from riktigrefactor import cli
from riktigrefactor.change_comment import change_comment
from riktigrefactor.comments_that_tools_read import TOOLS_THAT_READ, tool_that_reads
from riktigrefactor.protocol import ChangeCommentRequest, Position
from riktigrefactor.version import VERSION
from riktigrefactor.whole_comments import whole_comments
from riktigrefactor.workspace import Workspace

DOCUMENTATION = Path(__file__).parents[1] / "docs" / "change-comment.md"
PROGRAM = """\
import os  # noqa


# Orders of a customer.
class Order:
    # The sum.
    @property
    # Not cached.
    def total(self):  # in cents
        # Two of them.
        return 1 + 1  # the end
        # Nothing follows.

    # Below total.

    size = 3  # cm
    # At the end.
def report():
    pass


# About no declaration.

assert Order().total == 2
"""


def run_command(directory, capsys, *arguments, program=PROGRAM):
    (directory / "order.py").write_bytes(program.encode("utf-8"))
    file = str(directory / "order.py")
    where = ["--experimental", "--workspace", str(directory), "--file", file]
    exit_code = cli.main([arguments[0], *where, *arguments[1:]])
    printed = capsys.readouterr()
    return exit_code, printed.out.replace(VERSION, "VERSION"), printed.err


def test_the_subject_names_the_declaration_below_or_around_the_comment(
    tmp_path, capsys
):
    """
    # noqa                   . c Remove Comment in `order.py`
    # Orders of a customer.  . c Remove Comment in `Order`
    # The sum.               . c Remove Comment in `Order.total`
    # Not cached.            . c Remove Comment in `Order.total`
    # in cents               . c Remove Comment in `Order.total`
    # Two of them.           . c Remove Comment in `Order.total`
    # the end                . c Remove Comment in `Order.total`
    # Nothing follows.       . c Remove Comment in `Order.total`
    # Below total.           . c Remove Comment in `Order`
    # cm                     . c Remove Comment in `Order`
    # At the end.            . c Remove Comment in `Order`
    # About no declaration.  . c Remove Comment in `order.py`
    """
    lines = []
    for comment in re.findall("#.*", PROGRAM):
        pattern = f"({re.escape(comment)})"
        _, printed, _ = run_command(
            tmp_path,
            capsys,
            *("remove-comment", "--selection-pattern", pattern, "--commit-message"),
        )
        [subject] = re.findall("^. c .*", printed, re.MULTILINE)
        lines.append(f"{comment:<23}  {subject}")
    verify_inline("\n".join(lines))


def test_the_message_of_a_comment_that_a_tool_may_read(tmp_path, capsys):
    """
    . c Change Comment in `order.py`

    Behavior-preserving Change Comment across 1 file(s) (1 edit(s)).
    Other tools may be affected: warned tool-may-read-comment.

    Refactor: change-comment python order.py:1:12-1:18 {"newText":"# Needed."}
    Refactor-Tool: riktig-py VERSION
    """
    options = ["--range", "1:12-1:18", "--new-text", "# Needed.", "--commit-message"]
    _, printed, errors = run_command(tmp_path, capsys, "change-comment", *options)
    verify_inline(printed[printed.index(". c ") :])
    assert "warning [tool-may-read-comment]" in errors
    assert "comment-lost" not in errors


def test_a_dash_reads_the_new_text_from_stdin_as_utf_8(tmp_path, capsys, monkeypatch):
    new_text = "# Größe\r\n# in cm.\r\n".encode()
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(new_text), "ascii"))
    options = ["--selection-pattern", "(# Two of them.)", "--new-text", "-", "--apply"]

    exit_code, _, _ = run_command(tmp_path, capsys, "change-comment", *options)

    assert exit_code == 0
    changed = (tmp_path / "order.py").read_bytes().decode("utf-8")
    assert "\n        # Größe\n        # in cm.\n        return" in changed


def test_new_text_on_stdin_that_is_not_utf_8_is_a_mistake(
    tmp_path, capsys, monkeypatch
):
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(b"# \xe9"), "ascii"))
    options = ["--selection-pattern", "(# Two of them.)", "--new-text", "-"]

    exit_code, _, errors = run_command(tmp_path, capsys, "change-comment", *options)

    assert exit_code == cli.EXIT_ERROR
    assert "not UTF-8" in errors


def test_the_refusal_shows_the_whole_comment_at_the_start_and_where_it_is(
    tmp_path, capsys
):
    program = "# one\n# two\n# three\n"
    options = ["--range", "2:1-2:6", "--json"]
    _, printed, _ = run_command(
        tmp_path, capsys, "remove-comment", *options, program=program
    )

    [reason] = json.loads(printed)["reasons"]
    assert reason["code"] == "not-one-whole-comment"
    assert program.strip() in reason["message"]
    assert reason["location"]["start"] == {"line": 1, "column": 1}
    assert reason["location"]["end"] == {"line": 3, "column": 8}


@pytest.mark.parametrize("new_text", ["# \0", "# \ud800"])
def test_a_character_that_no_source_file_can_have_is_refused(new_text):
    workspace = Workspace.from_texts("/project", {"main.py": "# one\n"})
    one = (Position(1, 1), Position(1, 6))

    result = change_comment(
        ChangeCommentRequest("main.py", *one, new_text, experimental=True), workspace
    )

    assert [reason.code for reason in result.reasons] == ["new-text-not-one-comment"]


def test_a_change_of_a_comment_and_a_rename_beside_it_apply_together():
    program = "count = 1  # one\nassert count == 1\n"
    result, new_program = run_and_execute(
        program,
        [
            request("change-comment", (1, 12), (1, 17), newText="# The first."),
            request("rename", (1, 1), newName="total"),
        ],
    )
    assert statuses(result) == ["success", "success"]
    assert new_program == "total = 1  # The first.\nassert total == 1\n"


def documented_comments():
    text = DOCUMENTATION.read_text(encoding="utf-8")
    rows = re.findall(r"^\| `(#.*?)` \| (an? .*?) \| \[", text, re.MULTILINE)
    return [pytest.param(*row, id=row[0]) for row in rows]


@pytest.mark.parametrize(("comment", "tool"), documented_comments())
def test_every_documented_comment_is_recognized(comment, tool):
    assert tool_that_reads(comment) == tool
    if not comment.startswith(("#:", "# %%")):
        assert tool_that_reads(f"# why  {comment}") == tool


def test_every_tool_is_documented():
    assert {param.values[1] for param in documented_comments()} == set(TOOLS_THAT_READ)


@pytest.mark.parametrize(
    "comment",
    [
        "# the type: a string",
        "# region of interest",
        "# formatted",
        "# coverage is low",
        "# a pylint problem",
        "# see noqa",
        "# end of the snippet",
        "# 50%% more",
    ],
)
def test_prose_is_not_taken_for_a_comment_that_a_tool_reads(comment):
    assert tool_that_reads(comment) is None


def test_documentation_comments_do_not_form_a_run_with_others():
    text = "# one\n#: two\n#: three\n# four\n"
    comments = [text[c.start : c.end] for c in whole_comments(text)]
    assert comments == ["# one", "#: two\n#: three", "# four"]
