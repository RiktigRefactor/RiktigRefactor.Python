"""What the Python that a workspace is checked against says about code."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from riktigrefactor.protocol import RefusalError, RequestMistakeError
from riktigrefactor.target_python import (
    RUNNING_PYTHON,
    CompiledScope,
    DoesNotCompileError,
    Target,
)
from riktigrefactor.workspace import SourceFile, Workspace


def test_code_that_compiles():
    RUNNING_PYTHON.check_compiles("main.py", "x = 1\n")


def test_code_that_only_the_compiler_refuses():
    with pytest.raises(DoesNotCompileError, match="outside loop") as refusal:
        RUNNING_PYTHON.check_compiles("main.py", "x = 1\nbreak\n")

    assert refusal.value.lineno == 2


def test_a_workspace_is_loaded_for_a_target(tmp_path):
    (tmp_path / "main.py").write_bytes(b"x = 1\n")
    python_3_6 = Target((3, 6))

    assert Workspace.load(tmp_path, python_3_6).target is python_3_6


def test_the_target_says_whether_a_loaded_file_compiles(tmp_path):
    class TargetThatCompilesNothing(Target):
        def check_compiles(self, path: str, text: str) -> None:
            raise DoesNotCompileError("not in this version", 1, 1)

    (tmp_path / "main.py").write_bytes(b"x = 1\n")

    with pytest.raises(RefusalError, match="not in this version"):
        Workspace.load(tmp_path, TargetThatCompilesNothing((3, 6)))


def test_an_edited_workspace_has_the_same_target():
    python_3_6 = Target((3, 6))
    workspace = Workspace(
        Path("/project"), [SourceFile("main.py", "x = 1\n")], target=python_3_6
    )

    assert workspace.with_texts({"main.py": "x = 2\n"}).target is python_3_6


class TargetWithoutTomllib(Target):
    """As before Python 3.11, where `tomllib` is another package or a file of the project."""

    def standard_library_modules(self) -> frozenset[str]:
        return super().standard_library_modules() - {"tomllib"}


def test_the_target_says_what_an_import_means_while_loading(tmp_path):
    (tmp_path / "main.py").write_bytes(b"import tomllib\n")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "__init__.py").write_bytes(b"")
    (tmp_path / "src" / "tomllib.py").write_bytes(b"")

    workspace = Workspace.load(tmp_path, TargetWithoutTomllib((3, 10)))

    assert workspace.file("src/tomllib.py").module_name == "tomllib"


def test_the_target_says_what_an_import_from_outside_the_workspace_means(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / "main.py").write_bytes(b"import tomllib\n")
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "tomllib.py").write_bytes(b"")

    with pytest.raises(RequestMistakeError, match="imports tomllib from it"):
        Workspace.load(tmp_path / "lib", TargetWithoutTomllib((3, 10)))


def scope_in(scope: CompiledScope, name: str) -> CompiledScope:
    """Python 3.14 has a scope for annotations beside it, of another kind."""
    [found] = [
        child
        for child in scope.children
        if child.kind == "function" and child.name == name
    ]
    return found


def test_how_the_names_of_a_scope_are_looked_up():
    program = textwrap.dedent("""\
        def outer(first, second):
            global counter
            counter = print(first)
            def inner():
                return first
        """)

    outer = scope_in(RUNNING_PYTHON.module_scope("main.py", program), "outer")
    inner = scope_in(outer, "inner")

    assert outer.line == 1
    assert outer.parameters == ("first", "second")
    assert outer.names == {
        "first": "local",
        "second": "local",
        "counter": "declared global",
        "print": "implicit global",
        "inner": "local",
    }
    assert inner.names == {"first": "free"}


def test_scopes_of_code_that_does_not_compile():
    with pytest.raises(DoesNotCompileError, match="nonlocal"):
        RUNNING_PYTHON.module_scope("main.py", "nonlocal x\n")


def test_what_the_code_of_each_definition_is():
    program = textwrap.dedent("""\
        class Order:
            def total(self):
                return super().total()
        def numbers():
            yield 1
        """)

    codes = {
        code.name: code for code in RUNNING_PYTHON.compiled_codes("main.py", program)
    }

    assert "__class__" in codes["Order"].cells
    assert codes["numbers"].first_line == 4
    assert (
        codes["numbers"].generator_and_coroutine_flags
        != codes["total"].generator_and_coroutine_flags
    )
