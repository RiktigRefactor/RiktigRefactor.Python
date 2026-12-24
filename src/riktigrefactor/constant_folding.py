"""Whether CPython computes an expression once, when it compiles, so that every run gives the same object.

`return ('ab' * 2 + 'c', 1)` returns one tuple each time, shared by every call. A call put anywhere in it would make
each run build a new one. Which expressions CPython folds changes between versions, so an expression counts as folded
when it is made only of what some version may fold, or when the running Python compiles it to one constant.
"""

from __future__ import annotations

import ast
import copy
import dis
from collections.abc import Callable

from riktigrefactor import syntax_trees

_OPERATIONS_PYTHON_MAY_FOLD = (
    ast.Tuple,
    ast.UnaryOp,
    ast.BinOp,
    ast.BoolOp,
    ast.Compare,
    ast.IfExp,
    ast.Subscript,
    ast.Slice,
    ast.Starred,
)
_OPERATIONS_GIVING_ONE_OF_THEIR_PARTS = (ast.BoolOp, ast.IfExp, ast.Compare)
"""`a or b` and `a if c else b` give `a` or `b`, and a comparison gives True or False, so they make no new object."""
_PARTS_OF_AN_OPERATION = (
    ast.operator,
    ast.unaryop,
    ast.boolop,
    ast.cmpop,
    ast.expr_context,
)
_PLACEHOLDER = ast.Constant("riktigrefactor placeholder")


def is_inside_an_expression_python_folds(
    node: ast.expr, parents: dict[int, ast.AST]
) -> bool:
    """Whether an expression around the node, up to its statement, may be computed once when Python compiles it."""
    parent = parents.get(id(node))
    while isinstance(parent, ast.expr):
        if _may_make_a_new_object(parent) and _may_be_folded(parent):
            return True
        parent = parents.get(id(parent))
    return False


def would_be_inside_an_expression_python_folds(
    node: ast.expr,
    replacement: ast.expr,
    parent_of: Callable[[ast.AST], ast.AST | None],
) -> bool:
    """Whether an expression around the node, up to its statement, may be computed once when Python compiles it, once
    the node is replaced.
    """
    outermost = node
    while isinstance(parent_of(outermost), ast.expr):
        outermost = parent_of(outermost)
    stand_in = copy.deepcopy(replacement)
    replaced = copy.deepcopy(outermost, {id(node): stand_in})
    parents = {
        id(child): parent
        for parent in ast.walk(replaced)
        for child in ast.iter_child_nodes(parent)
    }
    return is_inside_an_expression_python_folds(stand_in, parents)


def _may_make_a_new_object(expression: ast.expr) -> bool:
    if isinstance(expression, ast.UnaryOp):
        return not isinstance(expression.op, ast.Not)
    return not isinstance(expression, _OPERATIONS_GIVING_ONE_OF_THEIR_PARTS)


def _may_be_folded(expression: ast.expr) -> bool:
    return _is_made_only_of_what_python_may_fold(
        expression
    ) or _compiles_to_one_constant(expression)


def _is_made_only_of_what_python_may_fold(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.Name):
        return node.id == "__debug__"
    if isinstance(node, _OPERATIONS_PYTHON_MAY_FOLD):
        return all(
            _is_made_only_of_what_python_may_fold(child)
            for child in ast.iter_child_nodes(node)
            if not isinstance(child, _PARTS_OF_AN_OPERATION)
        )
    return False


def _compiles_to_one_constant(expression: ast.expr) -> bool:
    """Whether the running Python compiles the expression, as the index of a subscript, to a single constant."""
    try:
        return _instructions_around(copy.deepcopy(expression)) == _instructions_around(
            copy.deepcopy(_PLACEHOLDER)
        )
    except (SyntaxError, ValueError):
        # What cannot be the index of a subscript in an async function, such as `yield from` or an assignment
        # target, is not a constant.
        return False


def _instructions_around(index: ast.expr) -> list[str]:
    """The instructions of `async def _(): _[index]`; an async function accepts `await` and `yield` in the index."""
    function = ast.AsyncFunctionDef(
        name="_",
        args=ast.arguments(
            posonlyargs=[], args=[], kwonlyargs=[], kw_defaults=[], defaults=[]
        ),
        decorator_list=[],
        body=[ast.Expr(ast.Subscript(ast.Name("_", ast.Load()), index, ast.Load()))],
    )
    module = ast.fix_missing_locations(ast.Module(body=[function], type_ignores=[]))
    code = compile(syntax_trees.compilable(module), "<constant folding>", "exec")
    function_code = next(c for c in code.co_consts if hasattr(c, "co_code"))
    return [
        _kind_of(instruction.opname)
        for instruction in dis.get_instructions(function_code)
    ]


def _kind_of(opname: str) -> str:
    if opname.startswith("LOAD_CONST") or opname == "LOAD_SMALL_INT":
        return "LOAD_CONST"
    return opname
