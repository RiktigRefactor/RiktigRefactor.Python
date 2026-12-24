"""Convert to Instance Method: turns a module-level function into a method of the class whose `self` every call passes.

See docs/convert-to-instance-method.md. It is the inverse of Move to Module Level, for a function that takes the
receiver as its first parameter: `f(self, a)` in a method of `C` becomes `self.f(a)`, and `def f` moves to the end of
`C`'s body.
"""

from __future__ import annotations

import argparse
import ast
import copy
import io
import re
import sys
import tokenize
import unicodedata
from collections.abc import Iterator

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.closed_classes import (
    class_whose_self_is,
    symbol_of_class,
    uses_of_class_other_than_calls,
    why_a_class_may_have_unseen_subclasses,
    why_class_definition_is_not_closed,
)
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.imports_of_another_file import check_no_import_only_may_mean
from riktigrefactor.instance_attributes import find_dynamic_attribute_access
from riktigrefactor.members_with_a_role import (
    check_function_has_no_role,
    check_has_no_role,
    role_of_method,
)
from riktigrefactor.names_in_strings import (
    find_access_by_spelling,
    global_may_be_rebound,
)
from riktigrefactor.protocol import (
    ALLOW_OPEN_CLASS_OPTION,
    ConvertToInstanceMethodRequest,
    Location,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    allow_open_class_from_options,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import (
    AtCursor,
    RefactoringDescriptor,
    required_name,
)
from riktigrefactor.rename_codes import OPEN_CLASS_WARNING
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.source_statements import (
    lines_of_statement,
    newline_of,
    statement_fills_its_lines,
    statement_start,
    string_continuation_lines,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.visible_outside import warnings_about
from riktigrefactor.workspace import SourceFile, Workspace


class ConvertToInstanceMethodCodes:
    """The refusal codes of Convert to Instance Method (see refusal-codes.md)."""

    NOT_A_MODULE_FUNCTION = "not-a-module-function"
    RECEIVER_NOT_FIRST_PARAMETER = "receiver-not-first-parameter"
    DEFINITION_CHANGES_IN_CLASS = "definition-changes-in-class"
    CALL_NOT_CONVERTIBLE = "call-not-convertible"
    FUNCTION_DEFINED_AFTER_CLASS = "function-defined-after-class"
    CLASS_NOT_CLOSED = "class-not-closed"
    METHOD_NAME_TAKEN = "method-name-taken"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"


_ATTRIBUTES_REACHING_CLASS_OR_FUNCTION = {"__class__", "__func__", "__dict__"}
_BUILTINS_REACHING_CLASS_OR_ATTRIBUTES = {"type"}
_STRING_WITH_SOURCE_TEXT_NODES = tuple(
    getattr(ast, name) for name in ("JoinedStr", "TemplateStr") if hasattr(ast, name)
)
_OPENING_PARENTHESIS = re.compile(r"\((?:[ \t\r\n\f]|#[^\r\n]*[\r\n])*")
_COMMA_BETWEEN_ARGUMENTS = re.compile(
    r"(?:[ \t\r\n\f]|#[^\r\n]*[\r\n])*,(?:[ \t\r\n\f]|#[^\r\n]*[\r\n])*"
)
_OPTIONAL_COMMA_BEFORE_CLOSING = re.compile(
    r"(?:[ \t\r\n\f]|#[^\r\n]*[\r\n])*(?:,(?:[ \t\r\n\f]|#[^\r\n]*[\r\n])*)?"
)
_ENCODING_DECLARATION = re.compile(r"^[ \t\f]*#.*?coding[:=]")


def _refuse(
    code: str,
    message: str,
    location: Location | None = None,
    suggestion: str | None = None,
) -> RefusalError:
    return RefusalError(code, message, location, suggestion)


class _ReceiverCall:
    """A call `f(self, ...)` whose first argument is the `self` of a method of `class_node`."""

    def __init__(self, call: ast.Call, class_node: ast.ClassDef) -> None:
        self.call = call
        self.receiver = call.args[0]
        self.class_node = class_node


@experimental_refactoring
def convert_to_instance_method(
    request: ConvertToInstanceMethodRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    function, symbol = _module_function_at(
        context, file, file.offset_of_position(request.position)
    )
    location = file.location_of_node(function)
    _check_receiver_is_first_parameter(function, request.receiver, location)
    _check_definition_behaves_the_same_in_a_class(file, function, location)
    check_no_import_only_may_mean(context, symbol)
    calls = _calls_passing_self(context, file, function, symbol, location)
    class_node = calls[0].class_node
    warnings = _check_class_is_closed(
        context, file, class_node, request.allow_open_class
    )
    if file.tree.body.index(function) > file.tree.body.index(class_node):
        raise _refuse(
            ConvertToInstanceMethodCodes.FUNCTION_DEFINED_AFTER_CLASS,
            f"{function.name} is defined after {class_node.name}, so a method could run before the function exists "
            "and raise NameError, which the method would not.",
            location,
        )
    _check_method_name_is_free(context, function.name, location)
    check_function_has_no_role(context, symbol, location)
    check_has_no_role(
        role_of_method(context, file, class_node, function.name),
        function.name,
        location,
    )
    check_dynamic_access(context, symbol, function.name)

    edits = [
        *_edits_moving_the_function(workspace, file, function, class_node),
        *(_edit_of_call(workspace, file, receiver_call) for receiver_call in calls),
    ]
    edits.sort(key=lambda edit: (edit.start.line, edit.start.column))
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    _verify_new_tree(new_workspace.file(file.path), file, function, class_node, calls)
    moved = warnings_about(
        context, symbol, f"would not find it: it is now a method of {class_node.name}"
    )
    return Success(workspace.root_text, tuple(edits), (*warnings, *moved))


def _module_function_at(
    context: AnalyzedWorkspace, file: SourceFile, offset: int
) -> tuple[ast.FunctionDef, Symbol]:
    at_cursor = context.bindings.occurrences_at_cursor(file.path, offset)
    if not at_cursor:
        raise _refuse(RefusalCodes.NO_SYMBOL, "There is no name at the cursor.")
    symbol = context.bindings.origin_of(at_cursor[0].symbol)
    definitions = context.bindings.binding_occurrences_of(symbol)
    if (
        symbol.kind is SymbolKind.BINDING
        and symbol.scope == ()
        and len(definitions) == 1
        and definitions[0].role is OccurrenceRole.DEFINITION
        and isinstance(definitions[0].node, ast.FunctionDef)
        and definitions[0].file == file.path
        and definitions[0].node in file.tree.body
        and not global_may_be_rebound(context, symbol)
    ):
        return definitions[0].node, symbol
    raise _refuse(
        ConvertToInstanceMethodCodes.NOT_A_MODULE_FUNCTION,
        "The cursor is not on a function that is defined once, with def, at the top level of this file, and that "
        "nothing else rebinds.",
    )


def _check_receiver_is_first_parameter(
    function: ast.FunctionDef, receiver: str, location: Location
) -> None:
    positional = [*function.args.posonlyargs, *function.args.args]
    is_first = bool(positional) and positional[0].arg == unicodedata.normalize(
        "NFKC", receiver
    )
    if not is_first or len(function.args.defaults) == len(positional):
        raise _refuse(
            ConvertToInstanceMethodCodes.RECEIVER_NOT_FIRST_PARAMETER,
            f"The receiver {receiver} is not the first positional parameter of {function.name}, without a default; "
            "a method receives its object as its first parameter.",
            location,
        )


def _check_definition_behaves_the_same_in_a_class(
    file: SourceFile, function: ast.FunctionDef, location: Location
) -> None:
    arguments = function.args
    all_arguments = [
        *arguments.posonlyargs,
        *arguments.args,
        *arguments.kwonlyargs,
        arguments.vararg,
        arguments.kwarg,
    ]
    defaults = [
        *arguments.defaults,
        *(d for d in arguments.kw_defaults if d is not None),
    ]
    if (
        function.decorator_list
        or getattr(function, "type_params", None)
        or function.returns is not None
        or any(a is not None and a.annotation is not None for a in all_arguments)
        or not all(isinstance(default, ast.Constant) for default in defaults)
    ):
        raise _refuse(
            ConvertToInstanceMethodCodes.DEFINITION_CHANGES_IN_CLASS,
            "The function has a decorator, type parameter, annotation, or non-constant default, which would be "
            "evaluated in the class body instead of at module level.",
            location,
        )
    if not statement_fills_its_lines(file, function):
        raise _refuse(
            RefusalCodes.INVALID_SELECTION,
            "The function does not fill its own lines.",
            location,
        )
    for name, start, end in _names_spelled_in(file, function):
        is_private = name.startswith("__") and not name.endswith("__")
        if is_private or name in ("super", "__class__"):
            why = "a private name, which the class would mangle"
            if not is_private:
                why = (
                    "zero-argument super() and __class__ refer to the class in a method"
                )
            raise _refuse(
                ConvertToInstanceMethodCodes.DEFINITION_CHANGES_IN_CLASS,
                f"The function uses {file.text[start:end]}: {why}.",
                file.location_of_offsets(start, end),
            )


def _names_spelled_in(
    file: SourceFile, function: ast.FunctionDef
) -> Iterator[tuple[str, int, int]]:
    """Each name in the source text of the function, normalized, with where it starts and ends."""
    start, end = statement_start(file, function), file.end_offset(function)
    first_line = file.position_of_offset(start).line
    for token in tokenize.generate_tokens(
        io.StringIO(file.text[start:end], newline="").readline
    ):
        if token.type == tokenize.NAME:
            line, column = token.start
            token_start = file.line_start_offset(first_line + line - 1) + column
            yield (
                unicodedata.normalize("NFKC", token.string),
                token_start,
                token_start + len(token.string),
            )
    if sys.version_info < (3, 12):
        yield from _names_spelled_in_f_strings(file, function)


def _names_spelled_in_f_strings(
    file: SourceFile, function: ast.FunctionDef
) -> Iterator[tuple[str, int, int]]:
    """Before Python 3.12, an f-string is one token. The place is that of the expression that holds the name."""
    for string in ast.walk(function):
        if not isinstance(string, ast.JoinedStr):
            continue
        for node in ast.walk(string):
            for field in ("id", "attr", "arg"):
                name = getattr(node, field, None)
                if isinstance(name, str):
                    yield name, file.start_offset(node), file.end_offset(node)


def _calls_passing_self(
    context: AnalyzedWorkspace,
    file: SourceFile,
    function: ast.FunctionDef,
    symbol: Symbol,
    location: Location,
) -> list[_ReceiverCall]:
    references = {
        id(o): o
        for o in [
            *context.bindings.occurrences_of(symbol),
            *context.bindings.occurrences_with_origin(symbol),
        ]
    }
    calls = []
    for occurrence in sorted(
        references.values(), key=lambda o: (o.file, o.start_offset)
    ):
        if occurrence.role is OccurrenceRole.DEFINITION and occurrence.node is function:
            continue
        calls.append(_receiver_call(context, file, function, occurrence))
    if not calls:
        raise _refuse(
            ConvertToInstanceMethodCodes.CALL_NOT_CONVERTIBLE,
            f"{function.name} is never called, so no call shows which class it belongs to.",
            location,
        )
    for receiver_call in calls:
        if receiver_call.class_node is not calls[0].class_node:
            raise _refuse(
                ConvertToInstanceMethodCodes.CALL_NOT_CONVERTIBLE,
                f"The calls pass self of methods of {calls[0].class_node.name} and of "
                f"{receiver_call.class_node.name}; a function can become a method of one class only.",
                file.location_of_node(receiver_call.call),
            )
    return calls


def _receiver_call(
    context: AnalyzedWorkspace,
    file: SourceFile,
    function: ast.FunctionDef,
    occurrence: Occurrence,
) -> _ReceiverCall:
    use_file = context.file(occurrence.file)
    where = use_file.location_of_offsets(occurrence.start_offset, occurrence.end_offset)

    def not_convertible(why: str) -> RefusalError:
        return _refuse(
            ConvertToInstanceMethodCodes.CALL_NOT_CONVERTIBLE,
            f"This use of {function.name} {why}.",
            where,
        )

    call = context.parents.of(use_file, occurrence.node)
    is_call = isinstance(call, ast.Call) and call.func is occurrence.node
    if (
        occurrence.file != file.path
        or occurrence.role is not OccurrenceRole.READ
        or not is_call
    ):
        raise not_convertible("is not a call in the file that defines it")
    if any(isinstance(a, ast.Starred) for a in call.args) or any(
        k.arg is None for k in call.keywords
    ):
        raise not_convertible(
            "unpacks arguments with * or **, so the receiver argument is not known"
        )
    if not call.args or not isinstance(call.args[0], ast.Name):
        raise not_convertible("does not pass a name as its first positional argument")
    class_node = class_whose_self_is(context, file, call.args[0])
    if class_node is None:
        raise not_convertible(
            "does not pass self: the first parameter, never rebound, of a method that is undecorated, is not "
            "__new__, __init_subclass__ or __class_getitem__, and is not used as a value in the class body; so the "
            "argument might not be an instance of the class"
        )
    if not call_binds_without_error(function.args, call):
        raise not_convertible(
            "would raise TypeError, whose message names the function, which would now be a method"
        )
    node = context.parents.of(file, call)
    while node is not None:
        if isinstance(node, _STRING_WITH_SOURCE_TEXT_NODES):
            raise not_convertible(
                "is inside an f-string or template string, which can show its source text"
            )
        node = context.parents.of(file, node)
    text_before_receiver = file.text[
        file.end_offset(call.func) : file.start_offset(call.args[0])
    ]
    if not _OPENING_PARENTHESIS.fullmatch(
        text_before_receiver
    ) or not _receiver_is_followed_by_comma_or_closing(file, call):
        raise not_convertible("has parentheses around its receiver argument")
    return _ReceiverCall(call, class_node)


def _end_of_receiver_argument(file: SourceFile, call: ast.Call) -> int:
    """Where the text after the receiver starts: the next argument, or the closing parenthesis."""
    following = [*call.args[1:], *call.keywords]
    if following:
        return min(file.start_offset(argument) for argument in following)
    return file.end_offset(call) - 1


def _receiver_is_followed_by_comma_or_closing(file: SourceFile, call: ast.Call) -> bool:
    between = file.text[
        file.end_offset(call.args[0]) : _end_of_receiver_argument(file, call)
    ]
    if len(call.args) > 1 or call.keywords:
        return _COMMA_BETWEEN_ARGUMENTS.fullmatch(between) is not None
    return _OPTIONAL_COMMA_BEFORE_CLOSING.fullmatch(between) is not None


def call_binds_without_error(arguments: ast.arguments, call: ast.Call) -> bool:
    """Whether a call without * or ** gives each parameter exactly one value, so it raises no TypeError on binding."""
    positional = [*arguments.posonlyargs, *arguments.args]
    positional_only_names = {a.arg for a in arguments.posonlyargs}
    if len(call.args) > len(positional) and arguments.vararg is None:
        return False
    filled = {a.arg for a in positional[: len(call.args)]}
    other_names = {a.arg for a in positional[len(call.args) :]} | {
        a.arg for a in arguments.kwonlyargs
    }
    for keyword in call.keywords:
        if keyword.arg in positional_only_names and arguments.kwarg is not None:
            continue
        if (
            keyword.arg in other_names
            and keyword.arg not in positional_only_names
            and keyword.arg not in filled
        ):
            filled.add(keyword.arg)
        elif (
            arguments.kwarg is None
            or keyword.arg in filled
            or keyword.arg in positional_only_names
        ):
            return False
    required_positional = positional[: len(positional) - len(arguments.defaults)]
    required_keyword_only = [
        a for a, d in zip(arguments.kwonlyargs, arguments.kw_defaults) if d is None
    ]
    return all(a.arg in filled for a in [*required_positional, *required_keyword_only])


def _check_class_is_closed(
    context: AnalyzedWorkspace,
    file: SourceFile,
    class_node: ast.ClassDef,
    allow_open_class: bool,
) -> list[RefactoringWarning]:
    location = file.location_of_node(class_node)

    def not_closed(
        why: str, where: Location = location, suggestion: str | None = None
    ) -> RefusalError:
        return _refuse(
            ConvertToInstanceMethodCodes.CLASS_NOT_CLOSED,
            f"{class_node.name} {why}, so self in its methods might not be an instance of it alone.",
            where,
            suggestion,
        )

    why = why_class_definition_is_not_closed(
        context, file, class_node
    ) or why_a_class_may_have_unseen_subclasses(
        context, symbol_of_class(context, file, class_node)
    )
    if why is not None:
        raise not_closed(why)
    warnings = []
    for where in uses_of_class_other_than_calls(
        context, symbol_of_class(context, file, class_node)
    ):
        message = "is used other than by calling it (such as a base class or a value)"
        if not allow_open_class:
            raise not_closed(
                message,
                where,
                f"To convert anyway, which can change behavior, set the option {ALLOW_OPEN_CLASS_OPTION}.",
            )
        warnings.append(
            RefactoringWarning(
                OPEN_CLASS_WARNING,
                f"{class_node.name} {message}, so its methods might receive other objects; the conversion can "
                "change what the program does.",
                where,
            )
        )
    return warnings


def _check_method_name_is_free(
    context: AnalyzedWorkspace, name: str, location: Location
) -> None:
    def taken(why: str, where: Location = location) -> RefusalError:
        return _refuse(
            ConvertToInstanceMethodCodes.METHOD_NAME_TAKEN,
            f"{name} cannot be a new method: {why}.",
            where,
        )

    if name.startswith("__") and name.endswith("__"):
        raise taken("Python looks up dunder names by spelling")
    for module in context.bindings.modules.values():
        for scope in module.scopes:
            if scope.kind is ScopeKind.CLASS and name in scope.bound_names:
                raise taken(
                    "a class body binds it", module.file.location_of_node(scope.node)
                )
    for occurrence in context.bindings.occurrences:
        if (
            occurrence.symbol.kind is SymbolKind.ATTRIBUTE
            and occurrence.symbol.name == name
        ):
            use_file = context.file(occurrence.file)
            where = use_file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
            raise taken(
                "an attribute with the name is used, which a method would hide or be hidden by",
                where,
            )
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if isinstance(node, newer_syntax.MatchClass) and name in node.kwd_attrs:
                raise taken(
                    "a class pattern matches an attribute with the name",
                    file.location_of_node(node),
                )


def check_dynamic_access(context: AnalyzedWorkspace, symbol: Symbol, name: str) -> None:
    def possible(description: str, where: Location | None) -> RefusalError:
        return _refuse(
            ConvertToInstanceMethodCodes.DYNAMIC_ACCESS_POSSIBLE,
            f"Code may reach {name}, an object's class, or a method's function by spelling or reflection: {description}.",
            where,
        )

    for _, description, where in find_access_by_spelling(context, [symbol]):
        raise possible(description, where)
    for _, description, where in find_dynamic_attribute_access(
        context, {name, *_ATTRIBUTES_REACHING_CLASS_OR_FUNCTION}
    ):
        raise possible(description, where)
    for occurrence in context.bindings.occurrences:
        origin = context.bindings.origin_of(occurrence.symbol)
        is_builtin = origin.kind is SymbolKind.BUILTIN or (
            origin.kind is SymbolKind.EXTERNAL and origin.module == "builtins"
        )
        is_reaching_builtin = (
            is_builtin and origin.name in _BUILTINS_REACHING_CLASS_OR_ATTRIBUTES
        )
        is_reaching_attribute = (
            occurrence.role is OccurrenceRole.ATTRIBUTE_READ
            and occurrence.symbol.kind is SymbolKind.ATTRIBUTE
            and occurrence.symbol.name in _ATTRIBUTES_REACHING_CLASS_OR_FUNCTION
        )
        if is_reaching_builtin or is_reaching_attribute:
            use_file = context.file(occurrence.file)
            where = use_file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
            raise possible(
                f"the use of {occurrence.source_name} in {occurrence.file}", where
            )


def _start_including_comments_above(file: SourceFile, statement: ast.stmt) -> int:
    """The start of the statement's line, or of the comment lines right above it (not a shebang or coding line)."""
    line = file.position_of_offset(statement_start(file, statement)).line
    while line > 1:
        previous = file.text[
            file.line_start_offset(line - 1) : file.line_start_offset(line)
        ]
        is_shebang_or_coding = line - 1 <= 2 and (
            previous.startswith("#!") or _ENCODING_DECLARATION.match(previous)
        )
        if not previous.startswith("#") or is_shebang_or_coding:
            break
        line -= 1
    return file.line_start_offset(line)


def _edits_moving_the_function(
    workspace: Workspace,
    file: SourceFile,
    function: ast.FunctionDef,
    class_node: ast.ClassDef,
) -> list[TextEdit]:
    newline = newline_of(file.text)
    start = _start_including_comments_above(file, function)
    end = lines_of_statement(file, function)[1]
    first_body_statement = class_node.body[0]
    body_start = statement_start(file, first_body_statement)
    indentation = file.text[
        file.line_start_offset(file.position_of_offset(body_start).line) : body_start
    ]
    last_body_statement = class_node.body[-1]
    if indentation.strip(" \t") or not statement_fills_its_lines(
        file, last_body_statement
    ):
        raise _refuse(
            RefusalCodes.INVALID_SELECTION,
            f"The body of {class_node.name} does not start on its own line.",
            file.location_of_node(class_node),
        )
    untouchable = string_continuation_lines(file.text)
    first_line = file.position_of_offset(start).line
    lines = []
    for number, line in enumerate(
        io.StringIO(file.text[start:end], newline=""), first_line
    ):
        if number not in untouchable and line.strip(" \t\r\n\f"):
            line = indentation + line
        lines.append(line)
    moved_text = "".join(lines)
    if not moved_text.endswith(("\n", "\r")):
        moved_text += newline
    insert_at = lines_of_statement(file, last_body_statement)[1]
    separator = newline
    if not file.text[:insert_at].endswith(("\n", "\r")):
        separator = newline * 2
    text_before = file.text[:start]
    if text_before == "" or re.search(r"(?:^|\n)[ \t]*\r?\n$", text_before):
        end += re.match(r"(?:[ \t]*\r?\n)*", file.text[end:]).end()
    return [
        workspace.edit(file.path, start, end, ""),
        workspace.edit(file.path, insert_at, insert_at, separator + moved_text),
    ]


def _edit_of_call(
    workspace: Workspace, file: SourceFile, receiver_call: _ReceiverCall
) -> TextEdit:
    call = receiver_call.call
    receiver_text = file.text[
        file.start_offset(receiver_call.receiver) : file.end_offset(
            receiver_call.receiver
        )
    ]
    function_text = file.text[file.start_offset(call.func) : file.end_offset(call.func)]
    function_end, receiver_start = (
        file.end_offset(call.func),
        file.start_offset(receiver_call.receiver),
    )
    opening = file.text[function_end:receiver_start]
    start = file.start_offset(call.func)
    return workspace.edit(
        file.path,
        start,
        _end_of_receiver_argument(file, call),
        f"{receiver_text}.{function_text}{opening}",
    )


def _verify_new_tree(
    new_file: SourceFile,
    file: SourceFile,
    function: ast.FunctionDef,
    class_node: ast.ClassDef,
    calls: list[_ReceiverCall],
) -> None:
    """The new tree is the old one with the def moved to the end of the class and each call made a method call."""
    expected = copy.deepcopy(file.tree)
    copy_of = {
        id(original): copied
        for original, copied in zip(ast.walk(file.tree), ast.walk(expected))
    }
    moved = copy_of[id(function)]
    expected.body.remove(moved)
    copy_of[id(class_node)].body.append(moved)
    for receiver_call in calls:
        copied_call = copy_of[id(receiver_call.call)]
        copied_call.func = ast.Attribute(
            value=copied_call.args[0], attr=function.name, ctx=ast.Load()
        )
        copied_call.args = copied_call.args[1:]
    if syntax_trees.dump(expected) != syntax_trees.dump(new_file.tree):
        raise _refuse(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "The converted program is not the expected one.",
        )


def _add_convert_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--receiver", required=True, help="the parameter that becomes the receiver"
    )
    command.add_argument(
        "--allow-open-class",
        action="store_true",
        help="convert even if the class is used other than by calling it; this can change behavior",
    )


DESCRIPTOR = RefactoringDescriptor(
    name="convert-to-instance-method",
    help="make a module-level function a method of the class whose self its calls pass",
    location_kind=AtCursor(),
    request_class=ConvertToInstanceMethodRequest,
    run=convert_to_instance_method,
    request_from_options=lambda location, options: ConvertToInstanceMethodRequest(
        location.file,
        location.start,
        required_name(options, "receiver"),
        allow_open_class_from_options(options),
        location.selection_pattern,
    ),
    add_command_line_options=_add_convert_options,
    request_from_command_line=lambda location, arguments: (
        ConvertToInstanceMethodRequest(
            location.file,
            location.start,
            arguments.receiver,
            arguments.allow_open_class,
            location.selection_pattern,
        )
    ),
)
