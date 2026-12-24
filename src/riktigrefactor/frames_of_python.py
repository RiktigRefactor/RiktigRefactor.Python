"""What of Python can give a frame, a traceback, the cells of a closure, or the locals or globals of a frame, so that
code can read variables by their names.

tests/derived_frames.py finds them in the running Python, by calling the functions of the modules that deal with frames
with what ordinary code has (exceptions, functions, generators, coroutines) and by reading the attributes of those, and a
test checks that these sets hold all that it finds. A class counts with all of its methods.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator
from typing import TYPE_CHECKING

from riktigrefactor.semantics import SymbolKind, attribute_names_spelled_by
from riktigrefactor.workspace import SourceFile

if TYPE_CHECKING:
    from riktigrefactor.dynamic_access import AnalyzedWorkspace

ATTRIBUTES_GIVING_FRAMES = frozenset(
    {
        "__closure__",
        "__traceback__",
        "ag_frame",
        "cr_frame",
        "f_back",
        "f_locals",
        "gi_frame",
        "tb_frame",
        "tb_next",
    }
)
"""Of exceptions, functions, generators, coroutines, frames, and tracebacks; `f_globals` and `__globals__` give only
globals, and are checked as globals."""
FUNCTIONS_GIVING_FRAMES = frozenset(
    [
        "gc.get_objects",
        "gc.get_referents",
        "gc.get_referrers",
        "inspect.currentframe",
        "inspect.getargvalues",
        "inspect.getasyncgenlocals",
        "inspect.getclosurevars",
        "inspect.getcoroutinelocals",
        "inspect.getgeneratorlocals",
        "inspect.getinnerframes",
        "inspect.getmembers",
        "inspect.getmembers_static",
        "inspect.getouterframes",
        "inspect.stack",
        "inspect.trace",
        "sys._current_exceptions",
        "sys._current_frames",
        "sys._getframe",
        "sys._setprofileallthreads",
        "sys._settraceallthreads",
        "sys.exc_info",
        "sys.last_traceback",
        "sys.setprofile",
        "sys.settrace",
        "threading.setprofile",
        "threading.setprofile_all_threads",
        "threading.settrace",
        "threading.settrace_all_threads",
        "traceback.StackSummary",
        "traceback.TracebackException",
        "traceback.walk_stack",
        "traceback.walk_tb",
    ]
)
"""Functions and classes of the standard library, by their dotted paths."""
_LAST_PARTS = {path.rpartition(".")[2] for path in FUNCTIONS_GIVING_FRAMES}


_ATTRIBUTES_READING_VARIABLES = {"__closure__", "f_locals"}
_FUNCTIONS_READING_VARIABLES = {
    "inspect.getargvalues",
    "inspect.getasyncgenlocals",
    "inspect.getclosurevars",
    "inspect.getcoroutinelocals",
    "inspect.getgeneratorlocals",
}
_KEYWORD_OF_TRACEBACK_READING_VARIABLES = "capture_locals"


def reads_of_variables(
    context: AnalyzedWorkspace,
) -> Iterator[tuple[SourceFile, ast.AST, str]]:
    """Each use, of those that `uses_of_frames` gives, that reads the variables of a function, and each
    `capture_locals`, with which traceback reads them. The others only give a frame, a traceback, or other objects, from
    which code of the workspace can get a variable only with one of these.
    """
    for file, node, written in uses_of_frames(context):
        if (
            written in _FUNCTIONS_READING_VARIABLES
            or not _ATTRIBUTES_READING_VARIABLES.isdisjoint(
                attribute_names_spelled_by(node)
            )
        ):
            yield file, node, written
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if _KEYWORD_OF_TRACEBACK_READING_VARIABLES in (
                getattr(node, "arg", None),
                getattr(node, "value", None),
            ):
                yield file, node, _KEYWORD_OF_TRACEBACK_READING_VARIABLES


_ATTRIBUTES_OF_CELLS = {"__closure__", "cell_contents"}


def uses_of_cells(
    files: Iterable[SourceFile],
) -> Iterator[tuple[SourceFile, ast.AST, str]]:
    """Each place that spells an attribute which gives the cells of a closure, or reads or writes one."""
    for file in files:
        for node in ast.walk(file.tree):
            for attribute in attribute_names_spelled_by(node):
                if attribute in _ATTRIBUTES_OF_CELLS:
                    yield file, node, attribute


def gives_frames(path: str) -> bool:
    """Whether the dotted path names one of the functions or classes, or a method of one of the classes."""
    return any(
        path == known or path.startswith(f"{known}.")
        for known in FUNCTIONS_GIVING_FRAMES
    )


def uses_of_frames(
    context: AnalyzedWorkspace,
) -> Iterator[tuple[SourceFile, ast.AST, str]]:
    """Each attribute, name, or import in the workspace that can give a frame, a traceback, or the cells of a closure,
    with how it is written.
    """
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            spelled_attributes = [
                attribute
                for attribute in attribute_names_spelled_by(node)
                if attribute in ATTRIBUTES_GIVING_FRAMES
            ]
            if spelled_attributes:
                yield file, node, f".{spelled_attributes[0]}"
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                for alias in node.names:
                    if gives_frames(f"{node.module}.{alias.name}"):
                        yield file, node, f"{node.module}.{alias.name}"
            elif (
                isinstance(node, (ast.Name, ast.Attribute))
                and _spelled(node) in _LAST_PARTS
            ):
                path = dotted_path_of(context, file, node)
                if path is not None and gives_frames(path):
                    yield file, node, path


def _spelled(node: ast.Name | ast.Attribute) -> str:
    return node.id if isinstance(node, ast.Name) else node.attr


def dotted_path_of(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr
) -> str | None:
    """The dotted path of what the name or attribute certainly is, in a module outside the workspace."""
    if not isinstance(node, (ast.Name, ast.Attribute)):
        return None
    certain = context.bindings.meanings.of_expression(file, node).certain
    if certain is not None:
        return (
            f"{certain.module}.{certain.name}".rstrip(".")
            if certain.kind is SymbolKind.EXTERNAL
            else None
        )
    if isinstance(node, ast.Name):
        return None
    owner = dotted_path_of(context, file, node.value)
    return None if owner is None else f"{owner}.{node.attr}"
