"""What each warning says about breaking something: the one place that classifies every warning code.

It decides the suggested commit message (the specification's commit-message-generation.md, "Results that warn that
something may break"). A new warning code is classified here; tests/test_commit_warnings.py fails until it is.
"""

from __future__ import annotations

from enum import Enum


class WarningKind(Enum):
    SOMETHING_MAY_BREAK = "something may break"
    """The result is not a provable refactoring: its message starts with `! r` and names the code."""
    CODE_OUTSIDE_MAY_BE_AFFECTED = "code outside the workspace may be affected"
    """Almost every change to a public declaration has it, so alone it keeps `. r`, and the body names the code."""
    OTHER_TOOLS_MAY_BE_AFFECTED = "other tools may be affected"
    """The program is the same, so it keeps the prefix, and the body names the code."""
    NOTHING_BREAKS = "nothing breaks"
    """The message does not mention it."""


KIND_OF_WARNING: dict[str, WarningKind] = {
    "annotation-reader-assumed": WarningKind.SOMETHING_MAY_BREAK,
    "attribute-reads-assumed": WarningKind.SOMETHING_MAY_BREAK,
    "boolean-assumed": WarningKind.SOMETHING_MAY_BREAK,
    "comment-lost": WarningKind.NOTHING_BREAKS,  # the behavior is the same
    "comment-not-moved": WarningKind.NOTHING_BREAKS,  # about what a comment says
    "commit-failed": WarningKind.NOTHING_BREAKS,  # about git, after the change
    "custom-equality-assumed": WarningKind.SOMETHING_MAY_BREAK,
    "dynamic-access": WarningKind.SOMETHING_MAY_BREAK,
    "earlier-release": WarningKind.SOMETHING_MAY_BREAK,
    "evaluation-order-changed": WarningKind.SOMETHING_MAY_BREAK,
    "fewer-evaluations": WarningKind.SOMETHING_MAY_BREAK,
    "framework-may-use": WarningKind.SOMETHING_MAY_BREAK,
    "import-change": WarningKind.SOMETHING_MAY_BREAK,
    "open-class": WarningKind.SOMETHING_MAY_BREAK,
    "string-matches-name": WarningKind.SOMETHING_MAY_BREAK,  # a lookup by the string fails
    "tool-may-read-comment": WarningKind.OTHER_TOOLS_MAY_BE_AFFECTED,
    "truth-tested-again": WarningKind.SOMETHING_MAY_BREAK,
    "type-hint-trusted": WarningKind.SOMETHING_MAY_BREAK,
    "visible-outside-workspace": WarningKind.CODE_OUTSIDE_MAY_BE_AFFECTED,
}
