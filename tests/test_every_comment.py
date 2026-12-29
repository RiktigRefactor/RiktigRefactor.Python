"""Removes and replaces every comment of the programs of the test cases and of our own source, and compares the result
with the original without asking the refactorings: only `ast` and `tokenize` say what is the same.
"""

from __future__ import annotations

import ast
import io
import sys
import tokenize
from collections import Counter
from pathlib import Path

import pytest
from test_cases import CASES_ROOT

from riktigrefactor.change_comment import change_comment
from riktigrefactor.protocol import (
    ChangeCommentRequest,
    RefusalError,
    RemoveCommentRequest,
    Success,
)
from riktigrefactor.remove_comment import remove_comment
from riktigrefactor.whole_comments import whole_comments
from riktigrefactor.workspace import Workspace

TESTS = Path(__file__).parent
SOURCE = TESTS.parent / "src" / "riktigrefactor"
GROUPS = {
    **{path.name: [path] for path in sorted(SOURCE.glob("*.py"))},
    "katas": sorted((TESTS / "katas").rglob("*.py")),
    **{
        directory.name: sorted(directory.glob("*/*/input/**/*.py"))
        for directory in sorted(CASES_ROOT.iterdir())
        if directory.is_dir()
    },
}
NEW_COMMENTS = ["# Changed.", "# Changed\n# on more\n# than one line."]


def code_of(text: str) -> list[tuple[int, str]]:
    without_meaning = (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE)
    lines = io.StringIO(text, newline="").readline
    return [
        (token.type, token.string)
        for token in tokenize.generate_tokens(lines)
        if token.type not in without_meaning
    ]


def comments_of(text: str) -> Counter[str]:
    lines = io.StringIO(text, newline="").readline
    return Counter(
        token.string.rstrip()
        for token in tokenize.generate_tokens(lines)
        if token.type == tokenize.COMMENT
    )


def check_is_same_program(old: str, new: str) -> None:
    assert ast.dump(ast.parse(old.encode())) == ast.dump(ast.parse(new.encode()))
    assert code_of(old) == code_of(new)


def without_indentation(comment: str) -> str:
    return "\n".join(line.strip() for line in comment.splitlines())


def refusals_of_every_edit(text: str) -> list[str]:
    try:
        workspace = Workspace.from_texts("/project", {"main.py": text})
    except RefusalError:
        return []  # the program needs another version of Python
    file = workspace.file("main.py")
    refusals = []
    try:
        comments = whole_comments(text)
    except RefusalError:  # and so does every edit; see test_lost_comments.py
        assert sys.version_info < (3, 12)
        return ["file-not-parseable"]
    for comment in comments:
        start = file.position_of_offset(comment.start)
        end = file.position_of_offset(comment.end)
        old_comment = Counter(
            without_indentation(text[comment.start : comment.end]).split("\n")
        )
        remove = RemoveCommentRequest("main.py", start, end, experimental=True)
        results = [(remove_comment(remove, workspace), Counter())]
        for new_text in NEW_COMMENTS:
            change = ChangeCommentRequest(
                "main.py", start, end, new_text, experimental=True
            )
            result = change_comment(change, workspace)
            results.append((result, Counter(new_text.split("\n"))))
        for result, new_comment in results:
            if not isinstance(result, Success):
                refusals.append(result.reasons[0].code)
                continue
            new = workspace.apply_edits(result.edits)["main.py"]
            check_is_same_program(text, new)
            assert comments_of(new) == comments_of(text) - old_comment + new_comment
    return refusals


@pytest.mark.parametrize("group", GROUPS)
def test_every_comment_can_be_removed_and_replaced(group):
    if group.endswith(".py") and sys.version_info < (3, 9):
        pytest.skip("loading our own source again and again takes minutes there")
    refusals = Counter()
    for path in GROUPS[group]:
        refusals.update(refusals_of_every_edit(path.read_bytes().decode("utf-8")))
    if group.endswith(".py"):
        assert not refusals
    else:  # programs with an encoding declaration, a comment after a backslash, and the like
        assert set(refusals) <= {
            "code-would-change",
            "comment-read-by-language",
            "comment-text-recorded",
            "file-not-parseable",
            "new-text-not-one-comment",
        }
