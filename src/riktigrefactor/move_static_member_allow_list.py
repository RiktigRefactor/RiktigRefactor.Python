"""The members and classes that Move static member accepts, and why each entry means the same in another class.

Everything else is refused, including syntax that a later version of Python adds. Entries are names of `ast` classes,
since some classes do not exist in every supported version. move_static_member.py narrows the entries further.
"""

from __future__ import annotations

import ast

_A_VALUE = "The value does not depend on where or when it is evaluated, and evaluating it runs no code and cannot fail."

ATTRIBUTE_VALUE_NODES: dict[str, str] = {
    "Constant": _A_VALUE,
    "Tuple": _A_VALUE,
    "List": _A_VALUE
    + " It is one object, as before; where the module may run twice, it is refused.",
    "Set": _A_VALUE + " Only of constants and tuples, which can be hashed.",
    "Dict": _A_VALUE
    + " Only with keys that are constants and tuples, which can be hashed.",
    "UnaryOp": "Only the sign of a number.",
    "UAdd": "Only the sign of a number.",
    "USub": "Only the sign of a number.",
    "Load": "Not evaluated.",
}

_SAME_STEPS = "Runs when the method is called, in the same order, on the same values."
_OWN_SCOPE = "A scope inside the method, which moves as a whole; the class bodies around a method are not in its scope."

STATIC_METHOD_NODES: dict[str, str] = {
    name: reason
    for names, reason in (
        (
            "Constant Load Store Del Name arguments arg keyword",
            "Names are locals, builtins, and, in the same file, globals; the binding of each is compared after the move.",
        ),
        (
            "BoolOp And Or IfExp Compare Eq NotEq Lt LtE Gt GtE Is IsNot In NotIn "
            "BinOp Add Sub Mult MatMult Div Mod Pow LShift RShift BitOr BitXor BitAnd FloorDiv UnaryOp Invert Not UAdd USub "
            "Attribute Subscript Slice Call Starred Tuple List Set Dict NamedExpr "
            "JoinedStr FormattedValue TemplateStr Interpolation",
            _SAME_STEPS,
        ),
        (
            "Expr Pass Return Assign AugAssign Delete Assert Raise If For While Break Continue With withitem "
            "Try TryStar ExceptHandler Match match_case MatchAs MatchClass MatchMapping MatchOr MatchSequence MatchSingleton "
            "MatchStar MatchValue Await Yield YieldFrom AsyncFor AsyncWith",
            _SAME_STEPS,
        ),
        (
            "AnnAssign",
            _SAME_STEPS + " The annotation of a local is not evaluated.",
        ),
        (
            "FunctionDef AsyncFunctionDef ClassDef Lambda ListComp SetComp DictComp GeneratorExp comprehension Nonlocal",
            _OWN_SCOPE + " Type parameters are refused.",
        ),
        (
            "Import ImportFrom alias",
            _SAME_STEPS
            + " A relative import is refused where the target is in another module.",
        ),
    )
    for name in names.split()
}
"""`global`, type parameters, and `type` statements are not here: they depend on the module or make scopes of their own."""

CLASS_BODY_STATEMENTS: dict[str, str] = {
    "Pass": "Does nothing.",
    "Expr": "Runs at the same time; it cannot see the member, since the bare name and locals() are refused.",
    "Assign": "As Expr. A value that binds the member's name is refused.",
    "AnnAssign": "As Assign.",
    "AugAssign": "As Assign.",
    "FunctionDef": "Binds another name, at the same time.",
    "AsyncFunctionDef": "Binds another name, at the same time.",
    "ClassDef": "Binds another name, at the same time.",
    "If": "Runs the same branch at the same time.",
    "Import": "Binds another name, at the same time.",
    "ImportFrom": "Binds another name, at the same time.",
}


def unsupported_value(value: ast.expr) -> ast.AST | None:
    """The first node of an attribute's value that is not a literal that can move."""
    if type(value).__name__ not in ATTRIBUTE_VALUE_NODES:
        return value
    if isinstance(value, ast.Constant):
        return None
    if isinstance(value, ast.UnaryOp):
        return None if _is_signed_number(value) else value
    if isinstance(value, (ast.Tuple, ast.List)):
        return next(
            (
                bad
                for element in value.elts
                if (bad := unsupported_value(element)) is not None
            ),
            None,
        )
    if isinstance(value, ast.Set):
        return next(
            (element for element in value.elts if not _is_hashable(element)), None
        )
    if isinstance(value, ast.Dict):
        if any(key is None or not _is_hashable(key) for key in value.keys):
            return value
        return next(
            (
                bad
                for element in value.values
                if (bad := unsupported_value(element)) is not None
            ),
            None,
        )
    return value


def _is_signed_number(value: ast.UnaryOp) -> bool:
    is_number = isinstance(value.operand, ast.Constant) and type(
        value.operand.value
    ) in (int, float, complex)
    return is_number and isinstance(value.op, (ast.USub, ast.UAdd))


def _is_hashable(value: ast.expr) -> bool:
    if isinstance(value, ast.Tuple):
        return all(_is_hashable(element) for element in value.elts)
    return isinstance(value, ast.Constant) or (
        isinstance(value, ast.UnaryOp) and _is_signed_number(value)
    )


def unsupported_syntax_in_method(method: ast.AST) -> ast.AST | None:
    return next(
        (
            node
            for node in ast.walk(method)
            if type(node).__name__ not in STATIC_METHOD_NODES
        ),
        None,
    )


def unsupported_class_body_statement(class_node: ast.ClassDef) -> ast.stmt | None:
    """The first statement of the body, or of an `if` in it, that the allow-list does not have."""
    pending = list(class_node.body)
    while pending:
        statement = pending.pop(0)
        if type(statement).__name__ not in CLASS_BODY_STATEMENTS:
            return statement
        if isinstance(statement, ast.If):
            pending = [*statement.body, *statement.orelse, *pending]
    return None
