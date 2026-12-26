"""What may change an attribute that is assumed to be a plain flag, for Replace Condition with Known Value."""

from __future__ import annotations

import ast
from collections.abc import Iterator, Sequence
from typing import Tuple

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.workspace import SourceFile

Place = Tuple[SourceFile, int, int]
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_NODES_THAT_RUN_NO_OTHER_CODE = (
    ast.Name, ast.Constant, ast.BoolOp, ast.UnaryOp, ast.Compare, ast.If, ast.Pass, ast.Assign, ast.Break, ast.Continue,
)  # fmt: skip
"""But a comparison other than `is`, a sign or `~` before a variable, and the truth of a variable can run code;
`_may_run_other_code` looks for these.
"""


def attribute_change(
    context: AnalyzedWorkspace,
    file: SourceFile,
    selection: ast.expr,
    spans: Sequence[tuple[int, int]],
    holder: str,
    attribute: str,
) -> Place | None:
    """Where an attribute with the name of the flag `holder.attribute`, of any object, is assigned or deleted by the code of the spans, or by code that
    it may run. Assignments by the attribute's spelling (`setattr`, `__dict__`) are not found.
    """
    assignments = list(_assignments(context, attribute))
    for assigning_file, node in assignments:
        start, end = assigning_file.start_offset(node), assigning_file.end_offset(node)
        if assigning_file is file and any(a <= start < b for a, b in spans):
            return assigning_file, start, end
    if not _may_run_other_code(file, spans, holder, attribute):
        return None
    an_init_may_run = _is_in_init(context, file, selection) or _calls_init(context)
    for assigning_file, node in _global_declarations(context, attribute):
        # The object may be a module, whose globals are its attributes.
        return (
            assigning_file,
            assigning_file.start_offset(node),
            assigning_file.end_offset(node),
        )
    for assigning_file, node in assignments:
        if an_init_may_run or not _is_set_on_self_in_init(
            context, assigning_file, node
        ):
            return (
                assigning_file,
                assigning_file.start_offset(node),
                assigning_file.end_offset(node),
            )
    return None


def _assignments(
    context: AnalyzedWorkspace, attribute: str
) -> Iterator[tuple[SourceFile, ast.Attribute]]:
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if (
                isinstance(node, ast.Attribute)
                and node.attr == attribute
                and not isinstance(node.ctx, ast.Load)
            ):
                yield file, node


def _global_declarations(
    context: AnalyzedWorkspace, name: str
) -> Iterator[tuple[SourceFile, ast.Global]]:
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if isinstance(node, ast.Global) and name in node.names:
                yield file, node


def _may_run_other_code(
    file: SourceFile, spans: Sequence[tuple[int, int]], holder: str, flag: str
) -> bool:
    """Reading the flag itself is assumed to run no code; the same attribute of another object can be a property."""
    for node in ast.walk(file.tree):
        if not hasattr(node, "lineno"):
            continue
        start = file.start_offset(node)
        if not any(a <= start < b for a, b in spans):
            continue
        if (
            isinstance(node, ast.Attribute)
            and node.attr == flag
            and isinstance(node.value, ast.Name)
            and node.value.id == holder
        ):
            continue
        if not isinstance(node, _NODES_THAT_RUN_NO_OTHER_CODE):
            return True
        if (
            isinstance(node, ast.UnaryOp)
            and not isinstance(node.op, ast.Not)
            and not isinstance(node.operand, ast.Constant)
        ):
            return True
        if isinstance(node, ast.Compare) and not all(
            isinstance(operator, (ast.Is, ast.IsNot)) for operator in node.ops
        ):
            return True
        if any(isinstance(tested, ast.Name) for tested in _tested_for_truth(node)):
            return True
    return False


def _tested_for_truth(node: ast.AST) -> list[ast.expr]:
    if isinstance(node, ast.BoolOp):
        return node.values
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return [node.operand]
    return [node.test] if isinstance(node, ast.If) else []


def _function_around(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST
) -> ast.AST | None:
    parent = context.parents.of(file, node)
    while parent is not None and not isinstance(parent, (*_FUNCTIONS, ast.Lambda)):
        parent = context.parents.of(file, parent)
    return parent


def _is_in_init(context: AnalyzedWorkspace, file: SourceFile, node: ast.AST) -> bool:
    return getattr(_function_around(context, file, node), "name", None) == "__init__"


def _is_set_on_self_in_init(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.Attribute
) -> bool:
    function = _function_around(context, file, node)
    if not isinstance(function, _FUNCTIONS) or function.name != "__init__":
        return False
    parameters = [*getattr(function.args, "posonlyargs", []), *function.args.args]
    return (
        isinstance(context.parents.of(file, function), ast.ClassDef)
        and bool(parameters)
        and isinstance(node.value, ast.Name)
        and node.value.id == parameters[0].arg
    )


def _calls_init(context: AnalyzedWorkspace) -> bool:
    """Whether code may run `__init__` on an object that exists already: anything that spells it, but
    `super().__init__` in another one.
    """
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if isinstance(node, ast.Constant) and node.value == "__init__":
                return True
            if not (isinstance(node, ast.Attribute) and node.attr == "__init__"):
                continue
            is_call_of_super = (
                isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Name)
                and node.value.func.id == "super"
            )
            if not (is_call_of_super and _is_in_init(context, file, node)):
                return True
    return False
