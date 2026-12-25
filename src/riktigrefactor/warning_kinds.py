"""Which warnings mean that something may break: the one place that classifies every warning code.

A result with such a warning is not a provable refactoring, so its commit message starts with `! r` and names the codes
(the specification's commit-message-generation.md, "Results that warn that something may break"). A new warning code is
classified here; tests/test_commit_warnings.py fails until it is.
"""

from __future__ import annotations

MEANS_THAT_SOMETHING_MAY_BREAK: dict[str, bool] = {
    "comment-lost": False,  # the behavior is the same
    "comment-not-moved": False,  # about what a comment says
    "commit-failed": False,  # about git, after the change
    "custom-equality-assumed": True,
    "dynamic-access": True,
    "evaluation-order-changed": True,
    "fewer-evaluations": True,
    "framework-may-use": True,
    "import-change": True,
    "open-class": True,
    "string-matches-name": True,  # a lookup by the string fails
    "visible-outside-workspace": True,
}
