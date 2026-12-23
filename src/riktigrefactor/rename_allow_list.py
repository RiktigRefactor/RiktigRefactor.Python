"""The names that Rename accepts, the places that spell them, and the syntax it understands, each with its reason.

Everything else is refused, including syntax that a later version of Python adds. Entries are names of `ast` classes,
since some classes do not exist in every supported version. rename.py narrows the entries further.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable

from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
)

_FOUND_BY_SCOPE_RULES = "The compiler resolves the name by its scope, so every place that spells it is known."

SCOPES_WITH_RENAMEABLE_NAMES: dict[ScopeKind, str] = {
    ScopeKind.MODULE: "Also reached as an attribute of the module and by spelling; both are followed or refused.",
    ScopeKind.FUNCTION: _FOUND_BY_SCOPE_RULES
    + " Parameters are also passed by keyword, which is traced or refused.",
    ScopeKind.LAMBDA: _FOUND_BY_SCOPE_RULES
    + " Parameters are also passed by keyword, which is traced or refused.",
    ScopeKind.COMPREHENSION: _FOUND_BY_SCOPE_RULES,
    ScopeKind.TYPE_PARAMETERS: _FOUND_BY_SCOPE_RULES
    + " Its `__name__` is a limitation.",
}
"""A name bound in a class body is an attribute, found by spelling on any object. The other scopes bind no names."""

ROLES_OF_A_RENAMED_NAME: dict[OccurrenceRole, str] = {
    OccurrenceRole.READ: "The name is looked up; the re-binding check proves that it finds the same binding.",
    OccurrenceRole.WRITE: "Binds the same variable under the new name.",
    OccurrenceRole.AUGMENTED_WRITE: "Reads and binds the same variable under the new name.",
    OccurrenceRole.ANNOTATION_ONLY: "Declares the same variable; a module's `__annotations__` is a limitation.",
    OccurrenceRole.DELETE: "Unbinds the same variable under the new name.",
    OccurrenceRole.DEFINITION: "Binds the function, class, or type alias; its `__name__` is a limitation.",
    OccurrenceRole.PARAMETER: "Binds the argument; keyword arguments are traced or refused.",
    OccurrenceRole.IMPORT_BINDING: "Renamed with the imported name, or after `as`; a plain `import m` is refused.",
    OccurrenceRole.IMPORT_SOURCE_NAME: "Names a global of a workspace module, which is renamed too.",
    OccurrenceRole.EXCEPT_NAME: "Binds and then unbinds the same variable under the new name.",
    OccurrenceRole.MATCH_CAPTURE: "Binds the same variable under the new name.",
    OccurrenceRole.TYPE_PARAMETER: "Binds the type parameter; its `__name__` is a limitation.",
    OccurrenceRole.GLOBAL_DECLARATION: "Declares the same module global under the new name.",
    OccurrenceRole.NONLOCAL_DECLARATION: "Declares the same variable of the enclosing function under the new name.",
    OccurrenceRole.ATTRIBUTE_READ: "Of a module that the binding model resolves: the same module global.",
    OccurrenceRole.ATTRIBUTE_WRITE: "Of a module that the binding model resolves: the same module global.",
    OccurrenceRole.ATTRIBUTE_DELETE: "Of a module that the binding model resolves: the same module global.",
    OccurrenceRole.KEYWORD_ARGUMENT: "Of a call whose callee the binding model resolves: the same parameter.",
}

SYNTAX_THAT_SPELLS_NAMES: dict[str, str] = {
    "Name": "`id` is a read, write, or delete.",
    "Attribute": "`attr` is a global of a module, or an attribute, which is not a name.",
    "FunctionDef": "`name` is a definition.",
    "AsyncFunctionDef": "`name` is a definition.",
    "ClassDef": "`name` is a definition.",
    "arg": "`arg` is a parameter.",
    "keyword": "`arg` is a keyword argument.",
    "alias": "`name` is an import source and `asname`, or else `name`, an import binding.",
    "ImportFrom": "`module` names a module; modules are not renamed.",
    "ExceptHandler": "`name` is bound and unbound.",
    "MatchAs": "`name` is a capture.",
    "MatchStar": "`name` is a capture.",
    "MatchMapping": "`rest` is a capture.",
    "MatchClass": "`kwd_attrs` are attributes, which are not names.",
    "Global": "`names` are declared.",
    "Nonlocal": "`names` are declared.",
    "TypeVar": "`name` is a type parameter.",
    "ParamSpec": "`name` is a type parameter.",
    "TypeVarTuple": "`name` is a type parameter.",
}

SYNTAX_WITHOUT_NAMES_OF_ITS_OWN = frozenset(
    [
        "Module",
        "Expression",
        "Interactive",
        "FunctionType",
        "TypeIgnore",
        "Constant",
        "Load",
        "Store",
        "Del",
        "BoolOp",
        "And",
        "Or",
        "IfExp",
        "Compare",
        "Eq",
        "NotEq",
        "Lt",
        "LtE",
        "Gt",
        "GtE",
        "Is",
        "IsNot",
        "In",
        "NotIn",
        "BinOp",
        "Add",
        "Sub",
        "Mult",
        "MatMult",
        "Div",
        "Mod",
        "Pow",
        "LShift",
        "RShift",
        "BitOr",
        "BitXor",
        "BitAnd",
        "FloorDiv",
        "UnaryOp",
        "Invert",
        "Not",
        "UAdd",
        "USub",
        "Subscript",
        "Slice",
        "Call",
        "Starred",
        "Tuple",
        "List",
        "Set",
        "Dict",
        "ListComp",
        "SetComp",
        "DictComp",
        "GeneratorExp",
        "comprehension",
        "Lambda",
        "arguments",
        "NamedExpr",
        "JoinedStr",
        "FormattedValue",
        "TemplateStr",
        "Interpolation",
        "Await",
        "Yield",
        "YieldFrom",
        "Return",
        "Assign",
        "AugAssign",
        "AnnAssign",
        "Delete",
        "TypeAlias",
        "Expr",
        "Pass",
        "Assert",
        "Raise",
        "If",
        "For",
        "AsyncFor",
        "While",
        "Break",
        "Continue",
        "With",
        "AsyncWith",
        "withitem",
        "Try",
        "TryStar",
        "Match",
        "match_case",
        "MatchOr",
        "MatchSequence",
        "MatchSingleton",
        "MatchValue",
        "Import",
    ]
)
"""The names in these are in the nodes inside them, which the list above has."""


def is_renameable(symbol: Symbol) -> bool:
    scope = symbol.scope[-1].kind if symbol.scope else ScopeKind.MODULE
    return symbol.kind is SymbolKind.BINDING and scope in SCOPES_WITH_RENAMEABLE_NAMES


def occurrence_that_is_not_allowed(
    occurrences: Iterable[Occurrence],
) -> Occurrence | None:
    return next((o for o in occurrences if o.role not in ROLES_OF_A_RENAMED_NAME), None)


def syntax_not_understood_in(tree: ast.AST) -> ast.AST | None:
    """The first node that could spell a name, or open a scope, in a way the binding model does not know."""
    for node in ast.walk(tree):
        name = type(node).__name__
        if (
            name not in SYNTAX_THAT_SPELLS_NAMES
            and name not in SYNTAX_WITHOUT_NAMES_OF_ITS_OWN
        ):
            return node
    return None
