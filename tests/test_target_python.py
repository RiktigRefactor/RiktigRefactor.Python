"""What the Python that a workspace is checked against says about code."""

from __future__ import annotations

from pathlib import Path

import pytest

from riktigrefactor.target_python import RUNNING_PYTHON, DoesNotCompileError, Target
from riktigrefactor.workspace import SourceFile, Workspace


def test_code_that_compiles():
    RUNNING_PYTHON.check_compiles("main.py", "x = 1\n")


def test_code_that_only_the_compiler_refuses():
    with pytest.raises(DoesNotCompileError, match="outside loop") as refusal:
        RUNNING_PYTHON.check_compiles("main.py", "x = 1\nbreak\n")

    assert (refusal.value.lineno, refusal.value.offset) == (2, 1)


def test_an_edited_workspace_has_the_same_target():
    python_3_6 = Target((3, 6))
    workspace = Workspace(
        Path("/project"), [SourceFile("main.py", "x = 1\n")], target=python_3_6
    )

    assert workspace.with_texts({"main.py": "x = 2\n"}).target is python_3_6
