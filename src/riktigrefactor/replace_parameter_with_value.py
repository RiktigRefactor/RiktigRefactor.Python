"""Replace Parameter with Value: when every call passes the same literal, assigns it in the body and drops the parameter.

See docs/replace-parameter-with-value.md.
"""

from __future__ import annotations

import ast
import copy
import re
from typing import Tuple, Union

from riktigrefactor import syntax_trees
from riktigrefactor.dynamic_access import AnalyzedWorkspace, find_dynamic_access
from riktigrefactor.function_uses import annotation_only_reads_names
from riktigrefactor.members_with_a_role import check_function_has_no_role
from riktigrefactor.protocol import (
    RefusalCodes,
    RefusalError,
    ReplaceParameterWithValueRequest,
    Result,
    Success,
    TextEdit,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.rename import _all_calls_of_function_if_known, _WhyCallsAreNotTraced
from riktigrefactor.reorder_parameters import check_no_text_names, names_of_function
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import Occurrence, OccurrenceRole, analyze_workspace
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


class ReplaceParameterWithValueCodes:
    """The refusal codes of Replace Parameter with Value (see refusal-codes.md)."""

    NOT_A_PARAMETER = "not-a-parameter"
    PARAMETER_NOT_REMOVABLE = "parameter-not-removable"
    CALLS_NOT_TRACED = "calls-not-traced"
    CALL_NOT_ANALYZABLE = "call-not-analyzable"
    ARGUMENT_VALUES_DIFFER = "argument-values-differ"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"


_Codes = ReplaceParameterWithValueCodes
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_FunctionNode = Union[ast.FunctionDef, ast.AsyncFunctionDef]
_SPACE = r"(?:[ \t\r\n]|#[^\r\n]*[\r\n])*"
_ONLY_A_COMMA = re.compile(rf"{_SPACE},{_SPACE}")
_ONLY_WHITESPACE = re.compile(_SPACE)
_ONLY_A_COMMA_AND_THE_CLOSING_PARENTHESIS = re.compile(rf"{_SPACE},?{_SPACE}\)")
_NUMBER_TYPES = (int, float, complex)

Span = Tuple[int, int]


@experimental_refactoring
def replace_parameter_with_value(
    request: ReplaceParameterWithValueRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    parameter_occurrence = _parameter_at(
        context, file, file.offset_of_position(request.position)
    )
    function = parameter_occurrence.scope.node
    assert isinstance(function, _FUNCTION_NODES)  # _parameter_at refuses a lambda
    parameter = parameter_occurrence.node
    function_file = context.file(parameter_occurrence.file)
    _check_parameter_is_plain(context, function_file, function, parameter)
    for _, description, where in find_dynamic_access(
        context, [parameter_occurrence.symbol]
    ):
        raise RefusalError(
            _Codes.DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may use the parameter {parameter_occurrence.source_name} by its spelling.",
            where,
        )
    function_symbol = next(
        occurrence.symbol
        for occurrence in context.bindings.module_of_file(
            function_file.path
        ).occurrences_of_node(function)
        if occurrence.role is OccurrenceRole.DEFINITION
    )
    if function_symbol.is_module_global:
        check_function_has_no_role(
            context, function_symbol, function_file.location_of_node(function)
        )
    calls = _every_call(context, function, function_file)
    check_no_text_names(
        context, function.name, names_of_function(context, function_symbol)
    )
    arguments = [
        (call_file, call, _argument_for(call_file, function, parameter, call))
        for call_file, call in calls
    ]
    value_file, value = _the_one_literal(arguments)

    value_text = value_file.text[
        value_file.start_offset(value) : value_file.end_offset(value)
    ]
    if "\n" in value_text or "\r" in value_text:
        value_text = f"({value_text})"
    assignment_text = f"{parameter_occurrence.source_name} = {value_text}"
    edits = [
        _edit_removing_parameter(context.workspace, function_file, function, parameter),
        _edit_inserting_assignment(
            context.workspace, function_file, function, assignment_text
        ),
    ]
    for call_file, call, argument in arguments:
        edits.append(
            _edit_removing_argument(context.workspace, call_file, call, argument)
        )
    edits.sort(key=lambda edit: (edit.file, edit.start.line, edit.start.column))
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    _verify_syntax_trees(
        workspace, new_workspace, edits, function, parameter, assignment_text, arguments
    )
    warnings = warnings_about(
        context,
        function_symbol,
        "would still pass the parameter that is gone",
    )
    return Success(workspace.root_text, tuple(edits), warnings)


def _parameter_at(
    context: AnalyzedWorkspace, file: SourceFile, offset: int
) -> Occurrence:
    bindings = context.bindings
    at_cursor = bindings.occurrences_at_cursor(file.path, offset)
    if not at_cursor:
        raise RefusalError(RefusalCodes.NO_SYMBOL, "There is no name at the cursor.")
    bound_by = bindings.binding_occurrences_of(at_cursor[0].symbol)
    parameters = [
        occurrence
        for occurrence in bound_by
        if occurrence.role is OccurrenceRole.PARAMETER
    ]
    if len(parameters) == 1 and isinstance(parameters[0].scope.node, _FUNCTION_NODES):
        return parameters[0]
    raise RefusalError(
        _Codes.NOT_A_PARAMETER,
        "The cursor is not on a parameter of a function defined with def.",
    )


def _positional_parameters(function: _FunctionNode) -> list[ast.arg]:
    return [*function.args.posonlyargs, *function.args.args]


def _default_of(function: _FunctionNode, parameter: ast.arg) -> ast.expr | None:
    arguments = function.args
    positional = _positional_parameters(function)
    if any(parameter is other for other in positional):
        index = next(i for i, other in enumerate(positional) if other is parameter)
        first_with_default = len(positional) - len(arguments.defaults)
        if index >= first_with_default:
            return arguments.defaults[index - first_with_default]
        return None
    index = next(
        i for i, other in enumerate(arguments.kwonlyargs) if other is parameter
    )
    return arguments.kw_defaults[index]


def _check_parameter_is_plain(
    context: AnalyzedWorkspace,
    file: SourceFile,
    function: _FunctionNode,
    parameter: ast.arg,
) -> None:
    arguments = function.args
    location = file.location_of_node(parameter)

    def refuse(why: str) -> RefusalError:
        return RefusalError(_Codes.PARAMETER_NOT_REMOVABLE, why, location)

    if parameter is arguments.vararg or parameter is arguments.kwarg:
        raise refuse("The parameter is *args or **kwargs.")
    if arguments.vararg is not None or arguments.kwarg is not None:
        raise refuse(
            "The function has *args or **kwargs, which a call may fill in ways the tool does not follow."
        )
    if parameter.annotation is not None and not annotation_only_reads_names(
        context, file, parameter.annotation
    ):
        raise refuse(
            "The parameter has an annotation, and evaluating it where the function is defined may run other code."
        )
    if _default_of(function, parameter) is not None:
        raise refuse("The parameter has a default value, so a call may leave it out.")


def _every_call(
    context: AnalyzedWorkspace, function: _FunctionNode, file: SourceFile
) -> list[tuple[SourceFile, ast.Call]]:
    calls = _all_calls_of_function_if_known(context, function)
    if isinstance(calls, _WhyCallsAreNotTraced):
        where = ""
        if calls.location is not None:
            where = f" (at {calls.location.file}:{calls.location.start.line})"
        raise RefusalError(
            _Codes.CALLS_NOT_TRACED,
            f"Not every call of {function.name} can be found, because {calls.description}{where}.",
            calls.location or file.location_of_node(function),
        )
    if not calls:
        raise RefusalError(
            _Codes.ARGUMENT_VALUES_DIFFER,
            f"{function.name} is never called, so there is no value to replace the parameter with.",
            file.location_of_node(function),
        )
    return calls


def _argument_for(
    file: SourceFile, function: _FunctionNode, parameter: ast.arg, call: ast.Call
) -> ast.expr | ast.keyword:
    """The argument that the call binds to the parameter: a positional argument, or a keyword argument."""
    location = file.location_of_node(call)

    def not_analyzable(why: str) -> RefusalError:
        return RefusalError(_Codes.CALL_NOT_ANALYZABLE, why, location)

    if any(isinstance(argument, ast.Starred) for argument in call.args):
        raise not_analyzable(
            "The call uses * unpacking, so which argument fills the parameter is not known."
        )
    if any(keyword.arg is None for keyword in call.keywords):
        raise not_analyzable(
            "The call uses ** unpacking, so which argument fills the parameter is not known."
        )
    arguments = function.args
    positional = _positional_parameters(function)
    if len(call.args) > len(positional):
        raise not_analyzable(
            "The call passes more positional arguments than the function takes, so it raises."
        )
    filled: dict[str, ast.expr | ast.keyword] = {
        positional_parameter.arg: argument
        for positional_parameter, argument in zip(positional, call.args)
    }
    by_keyword = {other.arg for other in [*arguments.args, *arguments.kwonlyargs]}
    for keyword in call.keywords:
        if (
            keyword.arg is None
            or keyword.arg not in by_keyword
            or keyword.arg in filled
        ):
            raise not_analyzable(
                f"The call passes {keyword.arg}= that the function does not accept, so it raises."
            )
        filled[keyword.arg] = keyword
    for other in [*positional, *arguments.kwonlyargs]:
        if other.arg not in filled and _default_of(function, other) is None:
            if other is parameter:
                raise RefusalError(
                    _Codes.ARGUMENT_VALUES_DIFFER,
                    f"The call does not pass {parameter.arg}, so it raises.",
                    location,
                )
            raise not_analyzable(f"The call does not pass {other.arg}, so it raises.")
    return filled[parameter.arg]


def _value_of(argument: ast.expr | ast.keyword) -> ast.expr:
    if isinstance(argument, ast.keyword):
        return argument.value
    return argument


def _is_immutable_literal(value: ast.expr) -> bool:
    if isinstance(value, ast.UnaryOp) and isinstance(value.op, (ast.UAdd, ast.USub)):
        return (
            isinstance(value.operand, ast.Constant)
            and type(value.operand.value) in _NUMBER_TYPES
        )
    return isinstance(value, ast.Constant)


def _the_one_literal(
    arguments: list[tuple[SourceFile, ast.Call, ast.expr | ast.keyword]],
) -> tuple[SourceFile, ast.expr]:
    first_file, _, first_argument = arguments[0]
    first_value = _value_of(first_argument)
    for file, _, argument in arguments:
        value = _value_of(argument)
        if not _is_immutable_literal(value):
            raise RefusalError(
                _Codes.ARGUMENT_VALUES_DIFFER,
                "This argument is not a literal such as a string, number, True, False, or None.",
                file.location_of_node(value),
            )
        if syntax_trees.dump(value) != syntax_trees.dump(first_value):
            raise RefusalError(
                _Codes.ARGUMENT_VALUES_DIFFER,
                "This argument is not the same literal that the other calls pass.",
                file.location_of_node(value),
            )
    return first_file, first_value


def _span_without_neighbor_gap(
    file: SourceFile, elements: list[Span], index: int
) -> Span | None:
    """The text to delete to remove one element of a comma-separated list, with one comma next to it, if only
    whitespace and that comma lie between it and its neighbor.
    """
    start, end = elements[index]
    if index + 1 < len(elements) and _ONLY_A_COMMA.fullmatch(
        file.text[end : elements[index + 1][0]]
    ):
        return start, elements[index + 1][0]
    if index > 0 and _ONLY_A_COMMA.fullmatch(file.text[elements[index - 1][1] : start]):
        return elements[index - 1][1], end
    return None


def _span_inside_parentheses(file: SourceFile, start: int, end: int) -> Span | None:
    """For the only element of a list: the text between the parentheses, if the rest of it is whitespace and a comma."""
    opening = file.text.rfind("(", 0, start)
    closing = _ONLY_A_COMMA_AND_THE_CLOSING_PARENTHESIS.match(file.text, end)
    if (
        opening < 0
        or closing is None
        or not _ONLY_WHITESPACE.fullmatch(file.text[opening + 1 : start])
    ):
        return None
    return opening + 1, closing.end() - 1


def _edit_removing_parameter(
    workspace: Workspace, file: SourceFile, function: _FunctionNode, parameter: ast.arg
) -> TextEdit:
    elements = []
    for other in [*_positional_parameters(function), *function.args.kwonlyargs]:
        default = _default_of(function, other)
        end_node = other if default is None else default
        elements.append((file.start_offset(other), file.end_offset(end_node), other))
    elements.sort(key=lambda element: element[0])
    index = next(i for i, element in enumerate(elements) if element[2] is parameter)
    spans = [(start, end) for start, end, _ in elements]
    if len(spans) == 1:
        span = _span_inside_parentheses(file, *spans[0])
    else:
        span = _span_without_neighbor_gap(file, spans, index)
    if span is None:
        raise RefusalError(
            _Codes.PARAMETER_NOT_REMOVABLE,
            "Removing the parameter would leave a lone * or /, or a line continuation next to it.",
            file.location_of_node(parameter),
        )
    return workspace.edit(file.path, span[0], span[1], "")


def _edit_removing_argument(
    workspace: Workspace,
    file: SourceFile,
    call: ast.Call,
    argument: ast.expr | ast.keyword,
) -> TextEdit:
    elements = sorted([*call.args, *call.keywords], key=file.start_offset)
    spans = [
        (file.start_offset(element), file.end_offset(element)) for element in elements
    ]
    index = next(i for i, element in enumerate(elements) if element is argument)
    span = None
    if len(spans) > 1:
        span = _span_without_neighbor_gap(file, spans, index)
    elif _ONLY_WHITESPACE.fullmatch(
        file.text[file.end_offset(call.func) : file.text.rfind("(", 0, spans[0][0])]
    ):
        span = _span_inside_parentheses(file, *spans[0])
    if span is None:
        raise RefusalError(
            _Codes.CALL_NOT_ANALYZABLE,
            "The argument is in parentheses, or a line continuation is next to it, so it cannot be removed "
            "cleanly.",
            file.location_of_node(argument),
        )
    return workspace.edit(file.path, span[0], span[1], "")


def _docstring_of(function: _FunctionNode) -> ast.stmt | None:
    first = function.body[0]
    if (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    ):
        return first
    return None


def _edit_inserting_assignment(
    workspace: Workspace,
    file: SourceFile,
    function: _FunctionNode,
    assignment_text: str,
) -> TextEdit:
    """Puts the assignment first in the body, after the docstring and above the comments over the first statement."""
    text = file.text
    newline = newline_of(text)
    docstring = _docstring_of(function)
    statements_after_docstring = (
        function.body[1:] if docstring is not None else function.body
    )
    location = file.location_of_node(function)
    cannot_insert = RefusalError(
        _Codes.PARAMETER_NOT_REMOVABLE,
        "The body of the function does not start on a line of its own, so the assignment cannot go first in it.",
        location,
    )
    if not statements_after_docstring:
        if not statement_fills_its_lines(file, docstring):
            raise cannot_insert
        start = statement_start(file, docstring)
        indentation = text[
            file.line_start_offset(file.position_of_offset(start).line) : start
        ]
        _, insert_at = lines_of_statement(file, docstring)
        prefix = ""
        if not text[:insert_at].endswith(("\n", "\r")):
            prefix = newline
        return workspace.edit(
            file.path,
            insert_at,
            insert_at,
            prefix + indentation + assignment_text + newline,
        )
    first = statements_after_docstring[0]
    start = statement_start(file, first)
    line = file.position_of_offset(start).line
    indentation = text[file.line_start_offset(line) : start]
    if indentation.strip(" \t\f") != "" or text[: file.line_start_offset(line)].rstrip(
        "\r\n"
    ).endswith("\\"):
        raise cannot_insert
    if docstring is not None:
        highest_line = file.position_of_offset(file.end_offset(docstring)).line + 1
    else:
        highest_line = file.position_of_offset(statement_start(file, function)).line + 1
    inside_strings = string_continuation_lines(text)
    while line - 1 >= highest_line and line - 1 not in inside_strings:
        previous = text[file.line_start_offset(line - 1) : file.line_start_offset(line)]
        if not previous.startswith(indentation + "#"):
            break
        line -= 1
    insert_at = file.line_start_offset(line)
    return workspace.edit(
        file.path, insert_at, insert_at, indentation + assignment_text + newline
    )


def _verify_syntax_trees(
    workspace: Workspace,
    new_workspace: Workspace,
    edits: list[TextEdit],
    function: _FunctionNode,
    parameter: ast.arg,
    assignment_text: str,
    arguments: list[tuple[SourceFile, ast.Call, ast.expr | ast.keyword]],
) -> None:
    """Each edited module is its old syntax tree with exactly the intended changes, whatever the text looks like."""
    copies: dict[str, dict[int, ast.AST]] = {}
    expected: dict[str, ast.Module] = {}
    for path in {edit.file for edit in edits}:
        tree = workspace.file(path).tree
        expected[path] = copy.deepcopy(tree)
        copies[path] = {
            id(old): new for old, new in zip(ast.walk(tree), ast.walk(expected[path]))
        }
    function_path = next(
        path for path, nodes in copies.items() if id(function) in nodes
    )
    new_function = copies[function_path][id(function)]
    new_arguments = new_function.args
    removed = copies[function_path][id(parameter)]
    for parameters in (new_arguments.posonlyargs, new_arguments.args):
        if removed in parameters:
            parameters.remove(removed)
    if removed in new_arguments.kwonlyargs:
        index = new_arguments.kwonlyargs.index(removed)
        del new_arguments.kwonlyargs[index]
        del new_arguments.kw_defaults[index]
    position = 1 if _docstring_of(function) is not None else 0
    new_function.body.insert(position, syntax_trees.parse(assignment_text).body[0])
    for call_file, call, argument in arguments:
        new_call = copies[call_file.path][id(call)]
        new_argument = copies[call_file.path][id(argument)]
        if isinstance(argument, ast.keyword):
            new_call.keywords.remove(new_argument)
        else:
            new_call.args.remove(new_argument)
    for path, tree in expected.items():
        if syntax_trees.dump(tree) != syntax_trees.dump(new_workspace.file(path).tree):
            raise RefusalError(
                RefusalCodes.INTERNAL_VERIFICATION_FAILED,
                f"{path} changed in a way other than removing the parameter and its arguments.",
            )


DESCRIPTOR = RefactoringDescriptor(
    name="replace-parameter-with-value",
    help="drop a parameter that every call passes the same literal, assigning it in the body",
    location_kind=AtCursor(),
    request_class=ReplaceParameterWithValueRequest,
    run=replace_parameter_with_value,
)
