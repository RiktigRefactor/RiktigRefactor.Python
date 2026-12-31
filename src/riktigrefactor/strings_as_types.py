"""Strings that are evaluated by name as types: string annotations, forward references, and strings that reach them."""

from __future__ import annotations

import ast
import re
from collections.abc import Container, Iterator

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.class_namespaces import origin_of_expression
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.name_locations import words_in_text
from riktigrefactor.protocol import Location, RefusalError
from riktigrefactor.rename_codes import RenameRefusalCodes
from riktigrefactor.semantics import OccurrenceRole, Symbol, SymbolKind
from riktigrefactor.workspace import SourceFile


def check_no_string_names_as_a_type(context: AnalyzedWorkspace, name: str) -> None:
    """For a refactoring that takes a global or a member of a class away from where it is: refuses when a string that is
    evaluated as a type later, such as `"typing.Literal[Order.LEVELS]"`, would look for it there.
    """
    found = string_annotation_naming(context, {name}) or string_used_as_a_type_naming(
        context, {name}, also_as_attributes=True
    )
    if found is not None:
        text, _, where = found
        raise RefusalError(
            RenameRefusalCodes.STRING_NAMES_SYMBOL,
            f"The string {text!r} names {name} and is used as a type, which is evaluated by name later; strings are not "
            "rewritten.",
            where,
        )
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if (
                isinstance(node, ast.Constant)
                and node.value == name
                and _is_put_into_a_text(context, file, node)
            ):
                raise RefusalError(
                    RenameRefusalCodes.STRING_NAMES_SYMBOL,
                    f"The string {name!r} is put into another string here, which may be used as a type and evaluated by "
                    "name later; strings are not rewritten.",
                    file.location_of_node(node),
                )


def _is_put_into_a_text(
    context: AnalyzedWorkspace, file: SourceFile, string: ast.Constant
) -> bool:
    """`"Annotated[int, {}]".format("check")`, `"".join(["Annotated[int, ", "check", "]"])`, and `%`."""
    child: ast.AST = string
    parent = context.parents.of(file, child)
    while isinstance(parent, (ast.List, ast.Tuple, ast.Dict, ast.Set, ast.keyword)):
        child, parent = parent, context.parents.of(file, parent)
    if isinstance(parent, ast.BinOp):
        return isinstance(parent.op, ast.Mod) and parent.right is child
    return (
        isinstance(parent, ast.Call)
        and parent.func is not child
        and isinstance(parent.func, ast.Attribute)
        and parent.func.attr in ("format", "format_map", "join")
    )


def string_annotation_naming(
    context: AnalyzedWorkspace, names: set[str]
) -> tuple[str, str, Location] | None:
    """The first string in an annotation, or in another place of a type, that has one of the names as a word: its text,
    the name, and where. It is evaluated by name in the module's globals (`typing.get_type_hints`, dataclasses).
    """
    for file, string in _strings_in_type_hints(context):
        named = names & words_in_text(string.value)
        if named:
            return str(string.value), min(named), file.location_of_node(string)
    return None


def names_in_annotations_kept_as_text(
    context: AnalyzedWorkspace,
) -> Iterator[tuple[SourceFile, ast.Name]]:
    """The names in the annotations of the files with `from __future__ import annotations`, where each annotation is a
    string that is evaluated by name later, in the globals of a module.
    """
    for file in context.workspace.files.values():
        if not has_the_future_import(file):
            continue
        for node in ast.walk(file.tree):
            for annotation in _annotations_of(node):
                for inner in ast.walk(annotation):
                    if isinstance(inner, ast.Name):
                        yield file, inner


def has_the_future_import(file: SourceFile) -> bool:
    return any(
        isinstance(statement, ast.ImportFrom)
        and statement.module == "__future__"
        and any(alias.name == "annotations" for alias in statement.names)
        for statement in file.tree.body
    )


def _annotations_of(node: ast.AST) -> list[ast.expr]:
    """The annotations of a function's parameters and result, or of an annotated assignment."""
    annotations: list[ast.expr | None] = []
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        arguments = node.args
        every_argument = [
            *arguments.posonlyargs,
            *arguments.args,
            *arguments.kwonlyargs,
        ]
        every_argument += [
            a for a in (arguments.vararg, arguments.kwarg) if a is not None
        ]
        annotations = [a.annotation for a in every_argument] + [node.returns]
    elif isinstance(node, ast.AnnAssign):
        annotations = [node.annotation]
    return [annotation for annotation in annotations if annotation is not None]


def places_of_strings_in_type_hints(
    context: AnalyzedWorkspace,
) -> frozenset[tuple[str, int]]:
    """The file and the offset of each string that `string_annotation_naming` looks at."""
    key = "places-of-strings-in-type-hints"
    if key not in context.cache:
        context.cache[key] = frozenset(
            (file.path, file.start_offset(string))
            for file, string in _strings_in_type_hints(context)
        )
    return context.cache[key]


def _strings_in_type_hints(
    context: AnalyzedWorkspace,
) -> Iterator[tuple[SourceFile, ast.Constant]]:
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            annotations: list[ast.expr] | list[ast.expr | None] = _annotations_of(node)
            if isinstance(node, (ast.Subscript, ast.Call)):
                annotations = _forward_reference_places(context, file, node)
            for annotation in annotations:
                if annotation is None:
                    continue
                for inner in ast.walk(annotation):
                    if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                        yield file, inner


def is_in_a_type_hint(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST
) -> bool:
    """Whether the node is in an annotation, or in the type that `cast`, `NewType` or `TypeVar` gets, which code uses only
    as a hint unless it evaluates or inspects it.
    """
    child, parent = node, context.parents.of(file, node)
    while parent is not None:
        if (
            isinstance(parent, (ast.arg, ast.AnnAssign)) and parent.annotation is child
        ) or (
            isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef))
            and parent.returns is child
        ):
            return True
        if isinstance(parent, ast.Call):
            return _is_a_type_for_a_typing_call(context, file, parent, child)
        if isinstance(parent, ast.stmt):
            return False
        child, parent = parent, context.parents.of(file, parent)
    return False


def _is_a_type_for_a_typing_call(
    context: AnalyzedWorkspace, file: SourceFile, call: ast.Call, part: ast.AST
) -> bool:
    origin = origin_of_expression(context, file, call.func)
    if (
        origin is None
        or origin.kind is not SymbolKind.EXTERNAL
        or origin.module not in _TYPING_MODULES
    ):
        return False
    if origin.name == "cast":
        return part in call.args[:1]
    return origin.name in ("NewType", "TypeVar") and part is not call.func


def string_used_as_a_type_naming(
    context: AnalyzedWorkspace,
    names: set[str],
    spans_to_skip: Container[tuple[str, int]] = (),
    *,
    also_as_attributes: bool = False,
) -> tuple[str, str, Location] | None:
    """The first string that reads as an expression naming one of the names, and that reaches a place where
    it is a type: `Box["Order"]` of a generic of the workspace, `Alias = "Order"` with `Alias` used in an annotation, or
    `f.__annotations__ = {"x": kind}` given the string as `kind`. Code that gets the string and evaluates it as a type
    outside the workspace, or by a name built at run time, is not seen (a documented limitation).
    """
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                continue
            if (file.path, file.start_offset(node)) in spans_to_skip:
                continue
            named = names & names_in_expression(
                node.value, also_attributes=also_as_attributes
            )
            if named and _reaches_a_type_position(context, file, node, set()):
                return node.value, min(named), file.location_of_node(node)
    return None


def names_in_expression(text: str, *, also_attributes: bool = False) -> set[str]:
    """The names that the text reads when it is evaluated as a Python expression; none when it is not one."""
    if not re.search(r"[^\W\d]", text) or len(text) > 2000:
        return set()
    try:
        tree = syntax_trees.parse(text.strip(), mode="eval")
    except (SyntaxError, ValueError):
        return set()
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    if also_attributes:
        names.update(n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute))
    return names


_READ_ROLES = (OccurrenceRole.READ, OccurrenceRole.ATTRIBUTE_READ)


def _reaches_a_type_position(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr, followed: set[Symbol]
) -> bool:
    """The value is in a type position, or is bound to a name, or passed to a parameter of a function of the workspace,
    that reaches one.
    """
    if _is_in_a_type_position(context, file, node):
        return True
    carrier = node
    parent = context.parents.of(file, carrier)
    while isinstance(
        parent,
        (
            ast.BinOp,
            ast.JoinedStr,
            ast.FormattedValue,
            ast.IfExp,
            ast.BoolOp,
            ast.List,
            ast.Tuple,
            ast.Set,
            ast.Dict,
            ast.Starred,
        ),
    ):
        if isinstance(parent, ast.IfExp) and parent.test is carrier:
            return False
        carrier, parent = parent, context.parents.of(file, parent)
    for symbol in _symbols_given_the_value(context, file, carrier, parent):
        origin = context.bindings.origin_of(symbol)
        if origin in followed:
            continue
        followed.add(origin)
        for occurrence in context.bindings.occurrences_with_origin(origin):
            if occurrence.role in _READ_ROLES and isinstance(occurrence.node, ast.expr):
                if _reaches_a_type_position(
                    context, context.file(occurrence.file), occurrence.node, followed
                ):
                    return True
    return False


def _symbols_given_the_value(
    context: AnalyzedWorkspace,
    file: SourceFile,
    value: ast.expr,
    parent: ast.AST | None,
) -> list[Symbol]:
    """The names that an assignment binds to the value, or the parameters that a call of a function of the workspace,
    spelled as a name, passes it to.
    """
    module = context.bindings.module_of_file(file.path)
    targets: list[ast.expr] = []
    if isinstance(parent, ast.Assign) and parent.value is value:
        targets = parent.targets
    elif (
        isinstance(parent, (ast.AnnAssign, ast.AugAssign, newer_syntax.NamedExpr))
        and parent.value is value
    ):
        targets = [parent.target]
    if targets:
        return [
            occurrence.symbol
            for target in targets
            for name in ast.walk(target)
            if isinstance(name, ast.Name)
            for occurrence in module.occurrences_of_node(name)
        ]
    if (
        not (isinstance(parent, ast.Call) and isinstance(parent.func, ast.Name))
        or parent.func is value
    ):
        return []
    keyword = next((k.arg for k in parent.keywords if k.value is value), None)
    index = next(
        (i for i, argument in enumerate(parent.args) if argument is value), None
    )
    symbols: list[Symbol] = []
    for occurrence in module.occurrences_of_node(parent.func):
        for binding in context.bindings.binding_occurrences_of(
            context.bindings.origin_of(occurrence.symbol)
        ):
            definition = binding.node
            if not isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            arguments = definition.args
            positional = [*arguments.posonlyargs, *arguments.args]
            parameters = (
                [p for p in [*positional, *arguments.kwonlyargs] if p.arg == keyword]
                if keyword
                else []
            )
            if index is not None:
                parameters = (
                    [positional[index]]
                    if index < len(positional)
                    else [arguments.vararg]
                    if arguments.vararg
                    else []
                )
            elif keyword is None or not parameters:
                parameters = [arguments.kwarg] if arguments.kwarg else []
            definition_module = context.bindings.module_of_file(binding.file)
            symbols.extend(
                o.symbol
                for parameter in parameters
                for o in definition_module.occurrences_of_node(parameter)
            )
    return symbols


_MODULES_THAT_TAKE_STRINGS_FOR_TYPES = frozenset(
    {"typing", "typing_extensions", "types", "annotationlib", "dataclasses"}
)


def _is_in_a_type_position(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr
) -> bool:
    """An annotation, a type alias, a bound of a type parameter, the slice of a subscript that is read, an argument of
    something from `typing` and its relatives, or a write to `__annotations__`.
    """
    child: ast.AST = node
    parent = context.parents.of(file, child)
    while parent is not None:
        if isinstance(parent, ast.arg) and parent.annotation is child:
            return True
        if (
            isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef))
            and parent.returns is child
        ):
            return True
        if isinstance(parent, ast.AnnAssign) and parent.annotation is child:
            return True
        if hasattr(ast, "TypeAlias") and isinstance(
            parent, (ast.TypeAlias, ast.TypeVar, ast.ParamSpec, ast.TypeVarTuple)
        ):
            return True
        if (
            isinstance(parent, ast.Subscript)
            and parent.slice is child
            and isinstance(parent.ctx, ast.Load)
        ):
            if not isinstance(
                parent.value,
                (ast.Dict, ast.List, ast.Tuple, ast.Set, ast.Constant, ast.JoinedStr),
            ):
                return True
        if isinstance(parent, ast.Call) and parent.func is not child:
            if _comes_from(
                context, file, parent.func, _MODULES_THAT_TAKE_STRINGS_FOR_TYPES
            ):
                return True
            if any(
                _mentions_annotations(argument)
                for argument in [parent.func, *parent.args]
            ):
                return True  # `setattr(f, "__annotations__", ...)`, `f.__annotations__.update(...)`
        if (
            isinstance(parent, (ast.Assign, ast.AugAssign, ast.AnnAssign))
            and parent.value is child
        ):
            targets = (
                parent.targets if isinstance(parent, ast.Assign) else [parent.target]
            )
            if any(_mentions_annotations(target) for target in targets):
                return True
        if isinstance(parent, ast.stmt):
            return False
        child, parent = parent, context.parents.of(file, parent)
    return False


def _mentions_annotations(node: ast.AST) -> bool:
    return any(
        getattr(inner, "id", None) in ("__annotations__", "__annotate__")
        or getattr(inner, "attr", None) in ("__annotations__", "__annotate__")
        or (
            isinstance(inner, ast.Constant)
            and inner.value in ("__annotations__", "__annotate__")
        )
        for inner in ast.walk(node)
    )


def _comes_from(
    context: AnalyzedWorkspace,
    file: SourceFile,
    callee: ast.expr,
    modules: frozenset[str],
) -> bool:
    root = callee
    while isinstance(root, ast.Attribute):
        root = root.value
    if not isinstance(root, ast.Name):
        return False
    for occurrence in context.bindings.module_of_file(file.path).occurrences_of_node(
        root
    ):
        origin = context.bindings.origin_of(occurrence.symbol)
        if (
            origin.kind in (SymbolKind.EXTERNAL, SymbolKind.MODULE)
            and (origin.module or "").partition(".")[0] in modules
        ):
            return True
    return False


_TYPING_MODULES = {"typing", "typing_extensions"}
_TYPING_CALLS_STARTING_WITH_THEIR_OWN_NAME = {
    "NamedTuple", "NewType", "ParamSpec", "TypeAliasType", "TypedDict", "TypeVar", "TypeVarTuple"
}  # fmt: skip


def _forward_reference_places(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.Subscript | ast.Call
) -> list[ast.expr]:
    """Where a string is a type outside an annotation: `Optional["Order"]`, `list["Order"]`, `cast("Order", x)`."""
    target = node.value if isinstance(node, ast.Subscript) else node.func
    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
        name, target = target.attr, target.value
    elif isinstance(target, ast.Name):
        name = target.id
    else:
        return []
    occurrences = context.bindings.module_of_file(file.path).occurrences_of_node(target)
    origins = [
        context.bindings.origin_of(occurrence.symbol) for occurrence in occurrences
    ]
    if any(
        origin.kind is SymbolKind.EXTERNAL and origin.module in _TYPING_MODULES
        for origin in origins
    ):
        name = next((origin.name for origin in origins if origin.name), name)
        if isinstance(node, ast.Subscript):
            return [] if name == "Literal" else [node.slice]
        values = [*node.args, *(k.value for k in node.keywords)]
        return (
            values[1:] if name in _TYPING_CALLS_STARTING_WITH_THEIR_OWN_NAME else values
        )
    is_generic = any(
        origin.kind in (SymbolKind.BUILTIN, SymbolKind.EXTERNAL) and origin.name
        for origin in origins
    )
    return [node.slice] if isinstance(node, ast.Subscript) and is_generic else []
