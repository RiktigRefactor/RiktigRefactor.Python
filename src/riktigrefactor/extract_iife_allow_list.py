"""The syntax that Extract Non-capturing Lambda / IIFE accepts, and why each entry means the same inside the generated function.

Everything else is refused, including syntax that a later version of Python adds. Entries are names of `ast` classes,
since some classes do not exist in every supported version. extract_iife.py narrows many entries further: it refuses, for
example, a `return` that would leave the generated function instead of the function that holds the selection.
"""

from __future__ import annotations

import ast


def _entries(*groups: tuple[str, str]) -> dict[str, str]:
    """Pairs of (names separated by spaces, the reason that holds for each of them)."""
    return {name: reason for names, reason in groups for name in names.split()}


SELECTED_NODES: dict[str, str] = _entries(
    (
        "Constant",
        "The value is the same. Whether two equal constants are one object is a limitation.",
    ),
    (
        "Name Load Store Del",
        "Every variable from outside is a parameter, and every write that later code can read is returned. "
        "Globals and builtins are looked up in the same namespaces.",
    ),
    (
        "BoolOp And Or IfExp Compare Eq NotEq Lt LtE Gt GtE Is IsNot In NotIn "
        "BinOp Add Sub Mult MatMult Div Mod Pow LShift RShift BitOr BitXor BitAnd FloorDiv UnaryOp Invert Not UAdd USub",
        "The operands are evaluated in the same order, as often, and the operator is looked up on their types.",
    ),
    (
        "Attribute Subscript Slice Call keyword Starred",
        "The object, then the arguments, are evaluated in the same order; attribute lookup does not depend on the caller. "
        "Callees that inspect their caller are refused (super, locals, eval, ...) or a limitation (frames).",
    ),
    (
        "Tuple List Set Dict",
        "A new object is built from the items, in the same order.",
    ),
    (
        "ListComp SetComp DictComp GeneratorExp comprehension Lambda arguments arg",
        "A scope of its own, which moves as a whole. What it reads from outside becomes a parameter of the generated "
        "function, and the variables that a later call could see change are refused.",
    ),
    (
        "NamedExpr",
        "Binds in the generated function; refused where the variable is used outside the selection.",
    ),
    (
        "JoinedStr FormattedValue TemplateStr Interpolation",
        "Formats the same values. The source text it records is compared with the original's.",
    ),
    (
        "Await Yield YieldFrom AsyncFor AsyncWith",
        "Only inside a function that the selection defines, which suspends by itself; refused elsewhere.",
    ),
    (
        "Return",
        "Only inside a function that the selection defines; refused elsewhere.",
    ),
    (
        "Assign AugAssign Delete",
        "The same steps in the same order. Writes that later code reads are returned, and refused where an exception, "
        "another function, or another module could see them missing. Outer variables are not deleted.",
    ),
    (
        "AnnAssign",
        "As Assign, inside a function, where the annotation is not evaluated or recorded; refused in a module or class.",
    ),
    (
        "Expr Pass Assert Raise If For While",
        "Control flow that ends inside the selection; an exception leaves the generated function as it left the selection. "
        "A bare raise is refused in an except* clause, which compares tracebacks.",
    ),
    (
        "Break Continue",
        "Only for a loop that is inside the selection; refused elsewhere.",
    ),
    (
        "With withitem Try TryStar ExceptHandler",
        "As a whole, so everything that the handlers and context managers protect stays inside them.",
    ),
    (
        "Match match_case MatchAs MatchClass MatchMapping MatchOr MatchSequence MatchSingleton MatchStar MatchValue",
        "The patterns test the same subject in the same order, and their captures are writes like any other.",
    ),
    (
        "FunctionDef AsyncFunctionDef ClassDef",
        "Only when nothing outside the selection uses the definition, since its qualified name changes; "
        "with type parameters, refused.",
    ),
    (
        "Import ImportFrom alias",
        "An import runs the same at any depth, and the bound name is a write; star, lazy, and __future__ imports, "
        "which are only allowed in a module, are refused.",
    ),
)

_STATEMENT_LIST = "The generated function and its call are statements of the same block, at the same place."
_EVALUATED_ONCE_IN_PLACE = "The call is evaluated where the selection was, as often, and gives the same object."

ENCLOSING_POSITIONS: dict[str, str] = _entries(
    (
        "Module.body FunctionDef.body AsyncFunctionDef.body ClassDef.body If.body If.orelse For.body For.orelse "
        "AsyncFor.body AsyncFor.orelse While.body While.orelse With.body AsyncWith.body Try.body Try.orelse Try.finalbody "
        "Try.handlers TryStar.body TryStar.orelse TryStar.finalbody TryStar.handlers ExceptHandler.body Match.cases "
        "match_case.body",
        _STATEMENT_LIST,
    ),
    (
        "FunctionDef.decorator_list AsyncFunctionDef.decorator_list ClassDef.decorator_list ClassDef.bases ClassDef.keywords "
        "FunctionDef.args AsyncFunctionDef.args Lambda.args arguments.defaults arguments.kw_defaults",
        "Evaluated once, when the definition runs, in the scope that the definition is in.",
    ),
    (
        "Expr.value Return.value Assign.value Assign.targets AugAssign.value AugAssign.target AnnAssign.value AnnAssign.target "
        "Delete.targets If.test While.test For.iter For.target AsyncFor.iter AsyncFor.target With.items AsyncWith.items "
        "withitem.context_expr withitem.optional_vars Raise.exc Raise.cause Assert.test Assert.msg Match.subject "
        "match_case.guard ExceptHandler.type",
        _EVALUATED_ONCE_IN_PLACE,
    ),
    (
        "BoolOp.values BinOp.left BinOp.right UnaryOp.operand IfExp.test IfExp.body IfExp.orelse Compare.left "
        "Compare.comparators NamedExpr.value Attribute.value Subscript.value Subscript.slice Slice.lower Slice.upper "
        "Slice.step Call.func Call.args Call.keywords keyword.value Starred.value Tuple.elts List.elts Set.elts Dict.keys "
        "Dict.values Await.value Yield.value YieldFrom.value",
        _EVALUATED_ONCE_IN_PLACE,
    ),
    (
        "Lambda.body ListComp.elt ListComp.generators SetComp.elt SetComp.generators DictComp.key DictComp.value "
        "DictComp.generators GeneratorExp.elt GeneratorExp.generators comprehension.target comprehension.iter "
        "comprehension.ifs",
        "The generated function is created again each time, so it gets the variables of that time.",
    ),
)
"""`Class.field`: each step from the selection out to the module. Annotations, patterns, f-strings, type parameters, and
type aliases are not here, since a call there is an error, is recorded as text, or is evaluated in a scope of its own."""


def unsupported_syntax_in(root: ast.AST) -> ast.AST | None:
    """The first node that the allow-list does not have."""
    return next(
        (node for node in ast.walk(root) if type(node).__name__ not in SELECTED_NODES),
        None,
    )


def unsupported_position_around(
    parents: dict[int, ast.AST], node: ast.AST
) -> str | None:
    """The innermost `Class.field` around the node that the allow-list does not have."""
    parent = parents.get(id(node))
    while parent is not None:
        position = f"{type(parent).__name__}.{_field_holding(parent, node)}"
        if position not in ENCLOSING_POSITIONS:
            return position
        node, parent = parent, parents.get(id(parent))
    return None


def _field_holding(parent: ast.AST, child: ast.AST) -> str:
    for name, value in ast.iter_fields(parent):
        if value is child or (
            isinstance(value, list) and any(item is child for item in value)
        ):
            return name
    raise AssertionError("a parent holds its child")
