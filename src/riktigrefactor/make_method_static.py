"""Make Method Static: turns an instance method of a closed class into a `@staticmethod` that takes its receiver.

See docs/make-method-static.md. `def total(self, qty)` becomes `@staticmethod def total(order, qty)`, and each call
`self.total(3)` in a method of the class becomes `Order.total(self, 3)`. It is the inverse of Convert to Instance Method.
"""

from __future__ import annotations

import argparse
import ast
import re
import unicodedata
from collections.abc import Callable

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.closed_classes import (
    METHODS_RECEIVING_THE_CLASS,
    class_whose_self_is,
    symbol_of_class,
    uses_of_class_other_than_calls,
    why_a_class_may_have_unseen_subclasses,
    why_class_definition_is_not_closed,
    why_the_class_cannot_be_named_at,
)
from riktigrefactor.convert_to_instance_method import (
    call_binds_without_error,
    check_dynamic_access,
)
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.instance_attributes import class_whose_instance_attribute_is_at
from riktigrefactor.matching_nodes import MatchingNodes
from riktigrefactor.members_with_a_role import check_has_no_role, role_of_method
from riktigrefactor.protocol import (
    Location,
    MakeMethodStaticRequest,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    Symbol,
    SymbolKind,
    analyze_workspace,
    mangled_name,
)
from riktigrefactor.soft_keywords import is_keyword
from riktigrefactor.source_statements import newline_of
from riktigrefactor.verification import verify_edits
from riktigrefactor.visible_outside import warnings_about
from riktigrefactor.workspace import SourceFile, Workspace

PASS_OPTION = "pass"
RECEIVER_NAME_OPTION = "receiverName"
_STRING_WITH_SOURCE_TEXT_NODES = tuple(
    getattr(ast, name) for name in ("JoinedStr", "TemplateStr") if hasattr(ast, name)
)
_OPENING_PARENTHESIS_AND_SPACE = re.compile(r"\(((?:[ \t\r\n\f]|#[^\r\n]*[\r\n])*)")
_EMPTY_ARGUMENT_LIST = re.compile(r"\((?:[ \t\r\n\f]|#[^\r\n]*[\r\n])*\)")
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)


class MakeMethodStaticCodes:
    """The refusal codes of Make Method Static (see refusal-codes.md)."""

    NOT_AN_INSTANCE_METHOD = "not-an-instance-method"
    RECEIVER_NAME_TAKEN = "receiver-name-taken"
    METHOD_USES_CLASS_CONTEXT = "method-uses-class-context"
    CALL_NOT_CONVERTIBLE = "call-not-convertible"
    CLASS_NOT_CLOSED = "class-not-closed"
    STATICMETHOD_NOT_BUILTIN = "staticmethod-not-builtin"


def _refuse(
    code: str,
    message: str,
    location: Location | None = None,
    suggestion: str | None = None,
) -> RefusalError:
    return RefusalError(code, message, location, suggestion)


def _snake_case(class_name: str) -> str:
    return re.sub(
        r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", class_name
    ).lower()


@experimental_refactoring
def make_method_static(
    request: MakeMethodStaticRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    method, class_node = _method_at(
        context, file, file.offset_of_position(request.position)
    )
    location = file.location_of_node(method)
    method_symbol = _symbol_of_method(context, file, method)
    _check_method_can_be_static(
        context, file, method, class_node, method_symbol, location
    )
    _check_class_is_closed(context, file, class_node)
    check_has_no_role(
        role_of_method(context, file, class_node, method.name), method.name, location
    )
    check_staticmethod_is_the_builtin(context, file, class_node, location)
    receiver_name = _new_receiver_name(
        request.receiver_name, class_node, method, location
    )
    calls = _calls_of_method(context, file, method, class_node)
    check_dynamic_access(context, method_symbol, method.name)

    receiver_parameter = [*method.args.posonlyargs, *method.args.args][0]
    receiver_symbol = (
        context.bindings.module_of_file(file.path)
        .occurrences_of_node(receiver_parameter)[0]
        .symbol
    )
    receiver_occurrences = context.bindings.occurrences_of(receiver_symbol)
    renames = receiver_name != receiver_parameter.arg
    edits = [_edit_adding_decorator(workspace, file, method)]
    if renames:
        edits.extend(
            _edits_renaming_receiver(
                workspace, context, file, receiver_occurrences, receiver_name, location
            )
        )
    edits.extend(
        _edit_of_call(workspace, file, call, class_node.name) for call in calls
    )
    edits.sort(key=lambda edit: (edit.start.line, edit.start.column))
    new_workspace = verify_edits(
        workspace,
        edits,
        edited_regions_are_rewritten=True,
        renamed_symbols={receiver_symbol: receiver_name} if renames else None,
    )
    _verify_new_tree(
        new_workspace.file(file.path),
        file,
        method,
        class_node,
        calls,
        receiver_occurrences,
        receiver_name,
    )
    warnings = warnings_about(
        context, method_symbol, "would have to pass the object as the first argument"
    )
    return Success(workspace.root_text, tuple(edits), warnings)


def _method_at(
    context: AnalyzedWorkspace, file: SourceFile, offset: int
) -> tuple[ast.FunctionDef | ast.AsyncFunctionDef, ast.ClassDef]:
    at_cursor = context.bindings.occurrences_at_cursor(file.path, offset)
    if not at_cursor:
        raise _refuse(RefusalCodes.NO_SYMBOL, "There is no name at the cursor.")
    cursor = at_cursor[0]
    not_a_method = _refuse(
        MakeMethodStaticCodes.NOT_AN_INSTANCE_METHOD,
        "The cursor is not on the def of a method, or on a self.method call of it, in a class at the top level of "
        "this file.",
    )
    if (
        cursor.role is OccurrenceRole.DEFINITION
        and isinstance(cursor.node, _FUNCTION_NODES)
        and cursor.file == file.path
    ):
        parent = context.parents.of(file, cursor.node)
        if isinstance(parent, ast.ClassDef):
            return cursor.node, parent
        raise not_a_method
    if (
        cursor.symbol.kind is SymbolKind.ATTRIBUTE
        and cursor.role is OccurrenceRole.ATTRIBUTE_READ
    ):
        found = class_whose_instance_attribute_is_at(context, cursor)
        class_node = None if found is None else found[1]
        if class_node is not None:
            definitions = [
                statement
                for statement in class_node.body
                if isinstance(statement, _FUNCTION_NODES)
                and statement.name == cursor.attribute_node.attr
            ]
            if len(definitions) == 1:
                return definitions[0], class_node
    raise not_a_method


def _symbol_of_method(
    context: AnalyzedWorkspace,
    file: SourceFile,
    method: ast.FunctionDef | ast.AsyncFunctionDef,
) -> Symbol:
    module = context.bindings.module_of_file(file.path)
    return [
        o
        for o in module.occurrences_of_node(method)
        if o.role is OccurrenceRole.DEFINITION
    ][0].symbol


def _check_method_can_be_static(
    context: AnalyzedWorkspace,
    file: SourceFile,
    method: ast.FunctionDef | ast.AsyncFunctionDef,
    class_node: ast.ClassDef,
    method_symbol: Symbol,
    location: Location,
) -> None:
    def not_an_instance_method(why: str, where: Location = location) -> RefusalError:
        return _refuse(
            MakeMethodStaticCodes.NOT_AN_INSTANCE_METHOD, f"{method.name} {why}.", where
        )

    positional = [*method.args.posonlyargs, *method.args.args]
    if method.decorator_list:
        raise not_an_instance_method(
            "has a decorator, which might make it something other than a plain method"
        )
    if (
        method.name.startswith("__") and method.name.endswith("__")
    ) or method.name in METHODS_RECEIVING_THE_CLASS:
        raise not_an_instance_method(
            "is a special method, which Python looks up by its spelling"
        )
    if not positional or len(method.args.defaults) == len(positional):
        raise not_an_instance_method(
            "has no first positional parameter without a default to be its receiver"
        )
    if (
        sum(
            1
            for statement in class_node.body
            if isinstance(statement, _FUNCTION_NODES) and statement.name == method.name
        )
        != 1
    ):
        raise not_an_instance_method("is not defined exactly once in the class")
    uses = context.bindings.occurrences_of(method_symbol)
    if len(context.bindings.binding_occurrences_of(method_symbol)) != 1 or any(
        o.role is not OccurrenceRole.DEFINITION for o in uses
    ):
        raise not_an_instance_method(
            "is bound or used by its name in the class body, so it might be used as a value"
        )
    for node in ast.walk(method):
        if isinstance(node, ast.Name) and unicodedata.normalize("NFKC", node.id) in (
            "super",
            "__class__",
        ):
            raise _refuse(
                MakeMethodStaticCodes.METHOD_USES_CLASS_CONTEXT,
                f"{method.name} uses {node.id}, which refers to the class or the instance of a method.",
                file.location_of_node(node),
            )


def _check_class_is_closed(
    context: AnalyzedWorkspace, file: SourceFile, class_node: ast.ClassDef
) -> None:
    location = file.location_of_node(class_node)
    why = why_class_definition_is_not_closed(
        context, file, class_node
    ) or why_a_class_may_have_unseen_subclasses(
        context, symbol_of_class(context, file, class_node)
    )
    where = location
    if why is None:
        for where in uses_of_class_other_than_calls(
            context, symbol_of_class(context, file, class_node)
        ):
            why = "is used other than by calling it (such as a base class or a value)"
            break
    if why is not None:
        raise _refuse(
            MakeMethodStaticCodes.CLASS_NOT_CLOSED,
            f"{class_node.name} {why}, so a subclass or another object might change which method is called.",
            where,
        )


def check_staticmethod_is_the_builtin(
    context: AnalyzedWorkspace,
    file: SourceFile,
    class_node: ast.ClassDef,
    location: Location,
) -> None:
    module = context.bindings.module_of_file(file.path)
    scopes = [module.scope_of(class_node), module.scope_of(file.tree)]
    shadowed = any(
        scope is not None and "staticmethod" in scope.bound_names for scope in scopes
    )
    star_imports = any(
        isinstance(node, ast.ImportFrom)
        and any(alias.name == "*" for alias in node.names)
        for node in ast.walk(file.tree)
    )
    if shadowed or star_imports:
        raise _refuse(
            MakeMethodStaticCodes.STATICMETHOD_NOT_BUILTIN,
            "staticmethod might not be the builtin here: the module or class binds it, or has a star import.",
            location,
        )


def _new_receiver_name(
    requested: str | None,
    class_node: ast.ClassDef,
    method: ast.FunctionDef | ast.AsyncFunctionDef,
    location: Location,
) -> str:
    name = unicodedata.normalize("NFKC", requested or _snake_case(class_node.name))
    receiver = [*method.args.posonlyargs, *method.args.args][0].arg
    if name == receiver:
        return name

    def taken(why: str) -> RefusalError:
        return _refuse(
            MakeMethodStaticCodes.RECEIVER_NAME_TAKEN,
            f"{name} cannot be the receiver: {why}.",
            location,
        )

    if not name.isidentifier() or is_keyword(name) or name.startswith("__"):
        raise taken("it is not a plain identifier")
    for node in ast.walk(method):
        used = []
        if isinstance(node, ast.Name):
            used = [node.id]
        elif isinstance(node, ast.arg):
            used = [node.arg]
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            used = node.names
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            used = [node.name]
        elif isinstance(node, ast.alias):
            used = [(node.asname or node.name).split(".")[0]]
        elif (isinstance(node, ast.ExceptHandler) and node.name) or (
            isinstance(node, (newer_syntax.MatchAs, newer_syntax.MatchStar))
            and node.name
        ):
            used = [node.name]
        elif isinstance(node, newer_syntax.MatchMapping) and node.rest:
            used = [node.rest]
        if any(unicodedata.normalize("NFKC", u) == name for u in used):
            raise taken("the method already uses that name")
    return name


def _calls_of_method(
    context: AnalyzedWorkspace,
    file: SourceFile,
    method: ast.FunctionDef | ast.AsyncFunctionDef,
    class_node: ast.ClassDef,
) -> list[ast.Call]:
    names = {method.name, mangled_name(method.name, class_node.name)}
    calls = []
    occurrences = [
        o
        for o in context.bindings.occurrences
        if o.symbol.kind is SymbolKind.ATTRIBUTE and o.symbol.name in names
    ]
    for occurrence in sorted(occurrences, key=lambda o: (o.file, o.start_offset)):
        use_file = context.file(occurrence.file)
        where = use_file.location_of_offsets(
            occurrence.start_offset, occurrence.end_offset
        )

        def not_convertible(why: str) -> RefusalError:
            return _refuse(
                MakeMethodStaticCodes.CALL_NOT_CONVERTIBLE,
                f"This use of {method.name} {why}.",
                where,
            )

        call = context.parents.of(use_file, occurrence.node)
        if (
            occurrence.file != file.path
            or occurrence.role is not OccurrenceRole.ATTRIBUTE_READ
            or not isinstance(call, ast.Call)
            or call.func is not occurrence.node
        ):
            raise not_convertible(
                "is not a call, in the file of the class, of the attribute of a plain name"
            )
        receiver = occurrence.node.value
        if (
            not isinstance(receiver, ast.Name)
            or class_whose_self_is(context, file, receiver) is not class_node
        ):
            raise not_convertible(
                "is not on self: the first parameter, never rebound, of an undecorated method of this class, so the "
                "receiver might be None or another object"
            )
        if any(isinstance(a, ast.Starred) for a in call.args) or any(
            k.arg is None for k in call.keywords
        ):
            raise not_convertible("unpacks arguments with * or **")
        with_receiver = ast.Call(
            func=call.func, args=[receiver, *call.args], keywords=call.keywords
        )
        if not call_binds_without_error(method.args, with_receiver):
            raise not_convertible("would raise TypeError, whose message might change")
        receiver_names = {
            a.arg for a in [*method.args.posonlyargs, *method.args.args][:1]
        } | {_snake_case(class_node.name)}
        if any(k.arg in receiver_names for k in call.keywords):
            raise not_convertible("passes a keyword named like the receiver")
        _check_call_can_name_the_class(context, file, call, class_node, not_convertible)
        calls.append(call)
    return calls


def _check_call_can_name_the_class(
    context: AnalyzedWorkspace,
    file: SourceFile,
    call: ast.Call,
    class_node: ast.ClassDef,
    not_convertible: Callable[[str], RefusalError],
) -> None:
    why = why_the_class_cannot_be_named_at(context, file, call, class_node.name)
    if why is not None:
        raise not_convertible(why)
    node = context.parents.of(file, call)
    while node is not None:
        if isinstance(node, _STRING_WITH_SOURCE_TEXT_NODES):
            raise not_convertible(
                "is inside an f-string or template string, which can show its source text"
            )
        node = context.parents.of(file, node)
    after_function = file.text[file.end_offset(call.func) : file.end_offset(call)]
    following = [*call.args, *call.keywords]
    if following:
        first = min(file.start_offset(argument) for argument in following)
        opening = file.text[file.end_offset(call.func) : first]
        if not _OPENING_PARENTHESIS_AND_SPACE.fullmatch(opening):
            raise not_convertible("has parentheses around its first argument")
    elif not _EMPTY_ARGUMENT_LIST.fullmatch(after_function):
        raise not_convertible("has something else in its empty argument list")
    if file.text[file.start_offset(call.func.value) : file.end_offset(call.func)] != (
        file.text[file.start_offset(call.func.value) : file.end_offset(call.func.value)]
        + "."
        + call.func.attr
    ):
        raise not_convertible(
            "has a comment or line break between self and the method name"
        )


def _edit_adding_decorator(
    workspace: Workspace,
    file: SourceFile,
    method: ast.FunctionDef | ast.AsyncFunctionDef,
) -> TextEdit:
    start = file.start_offset(method)
    line_start = file.line_start_offset(file.position_of_offset(start).line)
    indentation = file.text[line_start:start]
    if indentation.strip(" \t"):
        raise _refuse(
            RefusalCodes.INVALID_SELECTION,
            "The def does not start its own line.",
            file.location_of_node(method),
        )
    return workspace.edit(
        file.path,
        line_start,
        line_start,
        f"{indentation}@staticmethod{newline_of(file.text)}",
    )


def _edits_renaming_receiver(
    workspace: Workspace,
    context: AnalyzedWorkspace,
    file: SourceFile,
    occurrences: list[Occurrence],
    new_name: str,
    location: Location,
) -> list[TextEdit]:
    edits = []
    for occurrence in occurrences:
        if (
            not isinstance(occurrence.node, (ast.Name, ast.arg))
            or occurrence.file != file.path
        ):
            raise _refuse(
                MakeMethodStaticCodes.RECEIVER_NAME_TAKEN,
                "The receiver is declared global or nonlocal somewhere.",
                location,
            )
        node = context.parents.of(file, occurrence.node)
        while node is not None:
            if isinstance(node, _STRING_WITH_SOURCE_TEXT_NODES):
                raise _refuse(
                    MakeMethodStaticCodes.RECEIVER_NAME_TAKEN,
                    "The receiver is used inside an f-string or template string, which can show its source text.",
                    location,
                )
            node = context.parents.of(file, node)
        edits.append(
            workspace.edit(
                file.path, occurrence.start_offset, occurrence.end_offset, new_name
            )
        )
    return edits


def _edit_of_call(
    workspace: Workspace, file: SourceFile, call: ast.Call, class_name: str
) -> TextEdit:
    receiver = call.func.value
    receiver_text = file.text[file.start_offset(receiver) : file.end_offset(receiver)]
    start = file.start_offset(call.func)
    following = [*call.args, *call.keywords]
    if not following:
        return workspace.edit(
            file.path,
            start,
            file.end_offset(call),
            f"{class_name}.{call.func.attr}({receiver_text})",
        )
    first = min(file.start_offset(argument) for argument in following)
    opening = _OPENING_PARENTHESIS_AND_SPACE.fullmatch(
        file.text[file.end_offset(call.func) : first]
    )
    assert opening is not None  # _check_call_can_name_the_class refuses other calls
    space = opening.group(1)
    return workspace.edit(
        file.path,
        start,
        first,
        f"{class_name}.{call.func.attr}({receiver_text},{space or ' '}",
    )


def _verify_new_tree(
    new_file: SourceFile,
    file: SourceFile,
    method: ast.FunctionDef | ast.AsyncFunctionDef,
    class_node: ast.ClassDef,
    calls: list[ast.Call],
    receiver_occurrences: list[Occurrence],
    receiver_name: str,
) -> None:
    """The new tree is the old one with @staticmethod on the def, the receiver renamed, and each call made static."""
    copies = MatchingNodes()
    expected = copies.add_copy_of(file.tree)
    copies.of(method).decorator_list = [ast.Name(id="staticmethod", ctx=ast.Load())]
    for occurrence in receiver_occurrences:
        copied = copies.of(occurrence.node)
        if isinstance(copied, ast.Name):
            copied.id = receiver_name
        elif isinstance(copied, ast.arg):
            copied.arg = receiver_name
    for call in calls:
        copied_call = copies.of(call)
        method_of_receiver = copied_call.func
        assert isinstance(method_of_receiver, ast.Attribute)
        copied_call.func = ast.Attribute(
            value=ast.Name(id=class_node.name, ctx=ast.Load()),
            attr=method_of_receiver.attr,
            ctx=ast.Load(),
        )
        copied_call.args = [method_of_receiver.value, *copied_call.args]
    if syntax_trees.dump(expected) != syntax_trees.dump(new_file.tree):
        raise _refuse(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "The changed program is not the expected one.",
        )


def _receiver_name_from_options(options: dict[str, object]) -> str | None:
    if options.get(PASS_OPTION, "receiver") != "receiver":
        raise ValueError(
            f'the option "{PASS_OPTION}" can only be "receiver": Python has no members that cannot change.'
        )
    name = options.get(RECEIVER_NAME_OPTION)
    if name is not None and not isinstance(name, str):
        raise ValueError(f'the option "{RECEIVER_NAME_OPTION}" is a name.')
    return name


def _add_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--receiver-name",
        help="the name of the new receiver parameter (default: the class name in snake_case)",
    )


DESCRIPTOR = RefactoringDescriptor(
    name="make-method-static",
    help="make a method of a closed class a @staticmethod that takes its receiver as the first parameter",
    location_kind=AtCursor(),
    request_class=MakeMethodStaticRequest,
    run=make_method_static,
    request_from_options=lambda location, options: MakeMethodStaticRequest(
        location.file,
        location.start,
        _receiver_name_from_options(options),
        location.selection_pattern,
    ),
    add_command_line_options=_add_options,
    request_from_command_line=lambda location, arguments: MakeMethodStaticRequest(
        location.file,
        location.start,
        arguments.receiver_name,
        location.selection_pattern,
    ),
)
