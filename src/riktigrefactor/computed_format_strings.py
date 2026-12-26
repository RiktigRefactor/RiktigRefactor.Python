"""Format strings that the source does not show.

`"{0.item.total}".format(order)` looks up `item` and `total` by name, also on objects that the call does not get itself,
and so does a `logging.Formatter` with the style `{`. A literal format string shows its names; any other may have any name.
"""

from __future__ import annotations

import ast

from riktigrefactor.class_families import class_families
from riktigrefactor.class_namespaces import origin_of_expression
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_in_strings import global_may_be_rebound
from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.workspace import SourceFile

_METHODS_FORMATTING_TEXT = {"format", "format_map"}
_BUILTINS_GIVING_PLAIN_VALUES = {"bool", "float", "hex", "int", "len", "repr", "str"}
_CLASSES_OF_TEXT = {
    ("builtins", "str"),
    ("collections", "UserString"),
    ("string", "Formatter"),
}
_STYLES_THAT_LOOK_UP_NO_ATTRIBUTE = {"%", "$"}


def why_format_string_is_not_shown(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST
) -> str | None:
    if isinstance(node, ast.Attribute) and node.attr in _METHODS_FORMATTING_TEXT:
        if _formats_unknown_text(context, file, node):
            return f"a use of .{node.attr} with a format string that is not a literal"
    elif isinstance(node, ast.Call) and _makes_an_unknown_log_format(
        context, file, node
    ):
        return "a log format of the style { that is not a literal"
    return None


# ---- text.format(...) ----


def _formats_unknown_text(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.Attribute
) -> bool:
    call = context.parents.of(file, node)
    arguments = None
    if isinstance(call, ast.Call) and call.func is node:
        arguments = [*call.args, *(keyword.value for keyword in call.keywords)]
    if _is_the_class_of_text(context, file, node.value):  # `str.format(text, order)`
        if not arguments:
            return True
        text, *arguments = arguments
    else:
        text = node.value
        if _is_certainly_no_text(context, file, text):
            return False
    if _is_shown(context, file, text):
        return False
    return arguments is None or not all(
        _is_plain_value(context, file, argument) for argument in arguments
    )


def _is_the_class_of_text(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr
) -> bool:
    origin = origin_of_expression(context, file, node)
    return origin is not None and _path_of(origin) in _CLASSES_OF_TEXT


def _path_of(origin: Symbol) -> tuple[str, str]:
    module = "builtins" if origin.kind is SymbolKind.BUILTIN else origin.module
    return module, origin.name


def _is_shown(context: AnalyzedWorkspace, file: SourceFile, text: ast.expr) -> bool:
    """A literal, or a variable that only ever gets literals."""
    if isinstance(text, ast.Constant):
        return True
    if not isinstance(text, ast.Name):
        return False
    occurrences = context.bindings.module_of_file(file.path).occurrences_of_node(text)
    if len(occurrences) != 1:
        return False
    symbol = occurrences[0].symbol
    if symbol.kind is not SymbolKind.BINDING:
        return False
    bindings = context.bindings.binding_occurrences_of(symbol)
    if not bindings or global_may_be_rebound(context, symbol):
        return False
    for binding in bindings:
        assignment = context.parents.of(context.file(binding.file), binding.node)
        if (
            not isinstance(assignment, (ast.Assign, ast.AnnAssign))
            or isinstance(binding.node, ast.arg)
            or not isinstance(assignment.value, ast.Constant)
        ):
            return False
    return True


def _is_plain_value(
    context: AnalyzedWorkspace, file: SourceFile, argument: ast.expr
) -> bool:
    if isinstance(argument, (ast.Constant, ast.JoinedStr)):
        return True
    if not isinstance(argument, ast.Call):
        return False
    origin = origin_of_expression(context, file, argument.func)
    return (
        origin is not None
        and origin.kind is SymbolKind.BUILTIN
        and origin.name in _BUILTINS_GIVING_PLAIN_VALUES
    )


def _is_certainly_no_text(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr
) -> bool:
    """A module, or an object or class of the workspace that is not based on `str`, also `super()`."""
    origin = origin_of_expression(context, file, node)
    if (
        origin is not None
        and not origin.name
        and origin.kind is SymbolKind.EXTERNAL
        and origin.module.partition(".")[0] in STANDARD_LIBRARY_MODULES
    ):
        return True
    families = class_families(context)
    if isinstance(node, ast.Call):
        class_symbol = families.class_of_super(file, node)
        family = None if class_symbol is None else families.family_of(class_symbol)
    else:
        family = None
    family = family or families.family_of_receiver(file, node)
    return family is not None and not any(
        _may_be_based_on_text(context, member.file, member.node)
        for member in families.members(family)
    )


def _may_be_based_on_text(
    context: AnalyzedWorkspace, file: SourceFile, class_node: ast.ClassDef
) -> bool:
    """Directly; a base class of the workspace is in the same family."""
    for base in class_node.bases:
        origin = origin_of_expression(context, file, base)
        if origin is None:
            return True
        if origin.kind in (SymbolKind.BUILTIN, SymbolKind.EXTERNAL):
            module, _ = path = _path_of(origin)
            if (
                path in _CLASSES_OF_TEXT
                or module.partition(".")[0] not in STANDARD_LIBRARY_MODULES
            ):
                return True
    return False


# ---- logging ----


def _makes_an_unknown_log_format(
    context: AnalyzedWorkspace, file: SourceFile, call: ast.Call
) -> bool:
    """`logging.Formatter(text, style="{")`, also of a class based on it, and `logging.basicConfig(format=text, style="{")`."""
    if not _imports_logging(context):
        return False
    origin = origin_of_expression(context, file, call.func)
    is_of_logging = origin is not None and origin.module.partition(".")[0] == "logging"
    named = {keyword.arg: keyword.value for keyword in call.keywords}
    if None in named or any(isinstance(a, ast.Starred) for a in call.args):
        return is_of_logging and origin is not None and origin.name in _MAKING_FORMATS
    style = named.get("style", call.args[2] if len(call.args) > 2 else None)
    if style is None:
        return False
    if isinstance(style, ast.Constant):
        if style.value != "{":
            return False
    elif not is_of_logging and not _is_init_of_super(call):
        return False
    text = named.get("fmt", named.get("format", call.args[0] if call.args else None))
    return text is not None and not _is_shown(context, file, text)


_MAKING_FORMATS = {"Formatter", "basicConfig"}


def _is_init_of_super(call: ast.Call) -> bool:
    return isinstance(call.func, ast.Attribute) and call.func.attr == "__init__"


def _imports_logging(context: AnalyzedWorkspace) -> bool:
    key = "mentions logging"
    if key not in context.cache:
        context.cache[key] = any(
            "logging" in file.text for file in context.workspace.files.values()
        )
    return bool(context.cache[key])
