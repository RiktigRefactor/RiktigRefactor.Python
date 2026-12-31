# ruff: noqa
"""What the compiler and the parser of the running Python say about a text, in plain data.

The probe imports this module, so it must run on every Python that a project can have.
"""

import ast
import hashlib
import symtable
import sys
import types
import warnings
from typing import Dict, NamedTuple, Tuple

MYPY = False
if MYPY:
    pass


class DoesNotCompileError(Exception):
    """The attributes are those of `SyntaxError`."""

    def __init__(self, message, lineno, offset):
        # type: (str, int | None, int | None) -> None
        super().__init__(message)
        self.lineno = lineno
        self.offset = offset


class DoesNotParseError(DoesNotCompileError):
    """`message` is without the place."""


# What the compiler decided for a scope, as `symtable` says. `kind` is such as "module", "function", or "class";
# `parameters` are those of a function or lambda, in order, and of a comprehension too, such as `.0`; `names` says how
# each name is looked up: "free", "declared global", "local", or "implicit global".
CompiledScope = NamedTuple(
    "CompiledScope",
    [
        ("kind", str),
        ("name", str),
        ("line", int),
        ("parameters", Tuple[str, ...]),
        ("names", Dict[str, str]),
        ("children", Tuple["CompiledScope", ...]),
    ],
)


# The code object of a module, function, class, or other scope. `first_line` of a definition is that of its first
# decorator; `cells` are the variables that inner scopes use, which include `__class__` for a class whose methods use
# `super()`; the flags tell a plain function, a generator, a coroutine, and an asynchronous generator apart.
CompiledCode = NamedTuple(
    "CompiledCode",
    [
        ("name", str),
        ("first_line", int),
        ("cells", frozenset),
        ("generator_and_coroutine_flags", int),
    ],
)


_GENERATOR_AND_COROUTINE_FLAGS = 0x20 | 0x80 | 0x100 | 0x200
"""CO_GENERATOR, CO_COROUTINE, CO_ITERABLE_COROUTINE, and CO_ASYNC_GENERATOR (see the `inspect` module)."""


def check_compiles(path, text):
    # type: (str, str) -> None
    _compiled(path, text)


def compiled_codes(path, text):
    # type: (str, str) -> tuple[CompiledCode, ...]
    return tuple(
        CompiledCode(
            code.co_name,
            code.co_firstlineno,
            frozenset(code.co_cellvars),
            code.co_flags & _GENERATOR_AND_COROUTINE_FLAGS,
        )
        for code in _code_objects(_compiled(path, text))
    )


def module_scope(path, text):
    # type: (str, str) -> CompiledScope
    try:
        table = symtable.symtable(text, path, "exec")
    except (SyntaxError, ValueError) as error:
        raise _does_not_compile(error)
    return _scope_of(table)


def _compiled(path, text):
    # type: (str, str) -> types.CodeType
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return compile(text, path, "exec", dont_inherit=True)
    except (SyntaxError, ValueError) as error:
        raise _does_not_compile(error)


def _code_objects(code):
    # type: (types.CodeType) -> Iterator[types.CodeType]
    yield code
    for constant in code.co_consts:
        if isinstance(constant, types.CodeType):
            yield from _code_objects(constant)


def _does_not_compile(error):
    # type: (SyntaxError | ValueError) -> DoesNotCompileError
    return DoesNotCompileError(
        str(error), getattr(error, "lineno", None), getattr(error, "offset", None)
    )


def _scope_of(table):
    # type: (symtable.SymbolTable) -> CompiledScope
    return CompiledScope(
        str(table.get_type()),
        table.get_name(),
        table.get_lineno(),
        _parameters_of(table) if isinstance(table, symtable.Function) else (),
        {name: _how_it_is_looked_up(table, name) for name in table.get_identifiers()},
        tuple(_scope_of(child) for child in table.get_children()),
    )


def _parameters_of(function):
    # type: (symtable.Function) -> tuple[str, ...]
    if sys.version_info < (3, 6):  # get_parameters has another order
        return tuple(
            name for name in function._table.varnames[: len(function.get_parameters())]
        )
    return tuple(function.get_parameters())


def _how_it_is_looked_up(table, name):
    # type: (symtable.SymbolTable, str) -> str
    """`is_global` is avoided, as it takes every function named "top" for the module."""
    symbol = table.lookup(name)
    if symbol.is_free():
        return "free"
    if symbol.is_declared_global():
        return "declared global"
    if symbol.is_local():
        return "local"
    return "implicit global"


def truth_of_literals(text):
    # type: (str) -> tuple[bool, str, str]
    """The truth, or the name and the message of what the expression raises, which a warning counts as."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            value = eval(compile("(" + text + ")", "", "eval"), {"__builtins__": {}})
            return bool(value), "", ""
    except Exception as error:
        return False, type(error).__name__, str(error)


# ---- syntax trees ----


def tree_digest(filename, text, mode):
    # type: (str, str | bytes, str) -> str
    """Equal for two texts, or two versions of Python, exactly when the syntax trees are the same but for positions and
    for how versions of Python write the same thing. Raises `DoesNotParseError`.
    """
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = compile(text, filename, mode, ast.PyCF_ONLY_AST, True)
    except SyntaxError as error:
        raise DoesNotParseError(str(error.msg), error.lineno, error.offset)
    except ValueError as error:
        raise DoesNotParseError(str(error), None, None)
    return digest_of_tree(tree)


def digest_of_tree(tree):
    # type: (ast.AST) -> str
    """Writes the nodes in a fixed order, each with its number of parts, so that the text says which tree it is."""
    written = []  # type: list[str]
    left = [tree]  # type: list[object]
    write = written.append
    while left:
        value = left.pop()
        if isinstance(value, list):
            write("[%d" % len(value))
            left.extend(value)
        elif not isinstance(value, ast.AST):
            write(_text_of(value))
        else:
            replace = _REPLACED.get(type(value).__name__)
            if replace is not None:
                value = replace(value)
                if not isinstance(value, ast.AST):  # a constant
                    write("=" + _text_of(value[0]))
                    continue
            name = type(value).__name__
            write(name)
            if name == "Name":
                write(value.id)
                left.append(value.ctx)
                continue
            for field in value._fields:
                part = getattr(value, field, None)
                if part is None or part == 0 or part == []:
                    continue  # as an older Python that does not have the field
                write("." + field)
                left.append(part)
    return hashlib.sha256(
        "\n".join(written).encode("ascii", "backslashreplace")
    ).hexdigest()


def _text_of(value):
    # type: (object) -> str
    if type(value) is int:
        return "int:%x" % value  # a long one has no decimal text since Python 3.11
    return type(value).__name__ + ":" + ascii(value)


def _joined(node):
    # type: (ast.JoinedStr) -> ast.AST
    """Versions of Python split the constant parts of an f-string at different places."""
    parts = []  # type: list[ast.AST]
    text = ""
    for part in node.values:
        constant = _REPLACED.get(type(part).__name__, lambda node: node)(part)
        if isinstance(constant, tuple):
            text += constant[0]
            continue
        if text:
            parts.append(_PlainText(text))
            text = ""
        parts.append(part)
    if text:
        parts.append(_PlainText(text))
    return _Joined(parts)


class _PlainText(ast.AST):
    _fields = ("text",)


class _Joined(ast.AST):
    _fields = ("parts",)


class _Formatted(ast.AST):
    _fields = ("value", "conversion", "format_spec")


class _Singleton(ast.AST):
    _fields = ("text",)


class _Items(ast.AST):
    _fields = ("elts", "ctx")


def _formatted(node):
    # type: (ast.FormattedValue) -> ast.AST
    """Before Python 3.8, a format that is only text is no f-string."""
    format_spec = node.format_spec
    constant = _REPLACED.get(type(format_spec).__name__, lambda node: node)(format_spec)
    if isinstance(constant, tuple):
        format_spec = _Joined([_PlainText(constant[0])])
    return _Formatted(node.value, node.conversion, format_spec)


_REPLACED = {
    "Constant": lambda node: (node.value,),
    "Num": lambda node: (node.n,),
    "Str": lambda node: (node.s,),
    "Bytes": lambda node: (node.s,),
    "NameConstant": lambda node: (node.value,),
    "Ellipsis": lambda node: (Ellipsis,),
    "Index": lambda node: _without_replacement(node.value),
    "ExtSlice": lambda node: _Items(node.dims, ast.Load()),
    "MatchSingleton": lambda node: _Singleton(repr(node.value)),
    "Tuple": lambda node: _Items(node.elts, node.ctx),
    "JoinedStr": _joined,
    "FormattedValue": _formatted,
}
"""By the name of the class; a tuple holds a constant."""


def _without_replacement(node):
    # type: (ast.AST) -> object
    replace = _REPLACED.get(type(node).__name__)
    return node if replace is None else replace(node)
