"""Split Variable: gives one assignment of a local, and the reads that only it reaches, a new name.

See docs/split-variable.md. The reads it renames are those after the assignment in its block, up to and including the
value of the next `name = value` in that block. The tool refuses unless it can prove that the assignment's value
reaches no other read, and no other value reaches those reads.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from riktigrefactor.local_variables import (
    LocalVariableAtCursor,
    assignment_to_only_this_name,
    block_containing,
    is_in_generator_expression,
    local_variable_at,
)
from riktigrefactor.new_local_name import (
    NewLocalNameCodes,
    check_name_is_unused_in_function,
    check_new_local_name,
)
from riktigrefactor.protocol import (
    RefusalError,
    Result,
    SplitVariableRequest,
    Success,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import (
    AtCursor,
    RefactoringDescriptor,
    required_name,
)
from riktigrefactor.rename import end_of_closing_parentheses_and_comments
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import BINDING_ROLES, Occurrence, OccurrenceRole
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class SplitVariableCodes:
    """The refusal codes of Split Variable (see refusal-codes.md)."""

    NOT_A_SIMPLE_ASSIGNMENT = "not-a-simple-assignment"
    INVALID_IDENTIFIER = NewLocalNameCodes.INVALID_IDENTIFIER
    NAME_ALREADY_USED = NewLocalNameCodes.NAME_ALREADY_USED
    ASSIGNMENT_IN_LOOP = "assignment-in-loop"
    VARIABLE_USED_IN_NESTED_SCOPE = "variable-used-in-nested-scope"
    VARIABLE_CHANGED_BEFORE_NEXT_ASSIGNMENT = "variable-changed-before-next-assignment"
    VALUE_MAY_REACH_OTHER_USES = "value-may-reach-other-uses"
    VARIABLE_WOULD_STOP_BEING_LOCAL = "variable-would-stop-being-local"
    STRING_NAMES_SYMBOL = "string-names-symbol"
    SUPER_OR_CLASS_CELL = "super-or-class-cell"


_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_LOOP_NODES = (ast.For, ast.AsyncFor, ast.While)
_EXCEPTION_CATCHING_NODES = tuple(
    getattr(ast, name)
    for name in ("Try", "TryStar", "With", "AsyncWith")
    if hasattr(ast, name)
)
_INTERPOLATION_NODES = tuple(
    getattr(ast, name) for name in ("Interpolation",) if hasattr(ast, name)
)


@experimental_refactoring
def split_variable(request: SplitVariableRequest, workspace: Workspace) -> Result:
    check_selection_pattern(request, workspace)
    code = SplitVariableCodes.NOT_A_SIMPLE_ASSIGNMENT
    variable = local_variable_at(workspace, request.file, request.position, code)
    assignment = assignment_to_only_this_name(variable, variable.occurrence)
    if assignment is None or variable.occurrence.role is not OccurrenceRole.WRITE:
        raise RefusalError(
            code,
            "The cursor is not on the target of an assignment of the form `name = value`.",
        )
    check_new_local_name(request.new_name)
    function = _enclosing_function(variable, assignment)
    check_name_is_unused_in_function(variable.file, function, request.new_name)
    _check_not_in_loop_body(variable, assignment, function)
    _check_super_does_not_read_it(variable, function)
    renamed = _reads_reached_only_by(variable, assignment, function)
    edits = [
        workspace.edit(
            occurrence.file,
            occurrence.start_offset,
            occurrence.end_offset,
            request.new_name,
        )
        for occurrence in [variable.occurrence, *renamed]
    ]
    edits.sort(key=lambda edit: (edit.start.line, edit.start.column))
    renamed_spans = {
        (occurrence.file, occurrence.start_offset)
        for occurrence in [variable.occurrence, *renamed]
    }
    kept = frozenset(
        (occurrence.file, occurrence.start_offset)
        for occurrence in variable.all_occurrences()
        if (occurrence.file, occurrence.start_offset) not in renamed_spans
    )
    verify_edits(
        workspace,
        edits,
        renamed_symbols={variable.symbol: request.new_name},
        occurrences_keeping_their_name=kept,
    )
    return Success(workspace.root_text, tuple(edits))


def _enclosing_function(
    variable: LocalVariableAtCursor, assignment: ast.Assign
) -> ast.FunctionDef | ast.AsyncFunctionDef:
    parents = variable.context.parents
    node = parents.existing_parent_of(variable.file, assignment)
    while not isinstance(node, _FUNCTION_NODES):
        node = parents.existing_parent_of(variable.file, node)
    return node


def _ancestors_within_function(
    variable: LocalVariableAtCursor, node: ast.AST, function: ast.AST | None
) -> Iterator[tuple[ast.AST, ast.AST]]:
    """Yields (ancestor, child on the way down) from the node's parent up to, not including, the function (or the module)."""
    child = node
    parent = variable.context.parents.of(variable.file, node)
    while parent is not None and parent is not function:
        yield parent, child
        child = parent
        parent = variable.context.parents.of(variable.file, parent)


def _check_not_in_loop_body(
    variable: LocalVariableAtCursor, assignment: ast.Assign, function: ast.AST
) -> None:
    for ancestor, child in _ancestors_within_function(variable, assignment, function):
        if isinstance(ancestor, _LOOP_NODES) and any(
            statement is child for statement in ancestor.body
        ):
            raise RefusalError(
                SplitVariableCodes.ASSIGNMENT_IN_LOOP,
                "The assignment is in the body of a loop, so its value could reach the loop's earlier statements on "
                "the next iteration.",
                variable.file.location_of_node(ancestor),
            )


def _check_super_does_not_read_it(
    variable: LocalVariableAtCursor, function: ast.FunctionDef | ast.AsyncFunctionDef
) -> None:
    """Zero-argument `super()` reads the current value of the function's first parameter.

    So does one in a comprehension, which runs in the function's frame, and `super` under another name, which works only
    where the function uses the name `__class__`. Nested functions read their own first parameter, but are refused too.
    """
    arguments = function.args
    first = [*arguments.posonlyargs, *arguments.args][:1]
    if not first or (
        first[0].arg != variable.occurrence.source_name
        and first[0].arg != variable.symbol.name
    ):
        return
    for node in ast.walk(function):
        if isinstance(node, ast.Name) and node.id in ("super", "__class__"):
            raise RefusalError(
                SplitVariableCodes.SUPER_OR_CLASS_CELL,
                "The variable is the function's first parameter, which zero-argument super() reads.",
                variable.file.location_of_node(node),
            )


def _next_assignment_in_block(
    variable: LocalVariableAtCursor, assignment: ast.Assign
) -> tuple[list[ast.stmt], ast.Assign | None]:
    """The statements after the assignment in its block, and the next `name = value` among them, if any."""
    block = block_containing(variable, assignment)
    following = block[block.index(assignment) + 1 :]
    for index, statement in enumerate(following):
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            target = statement.targets[0]
            if isinstance(target, ast.Name) and _binds_the_variable(variable, target):
                return following[:index], statement
    return following, None


def _binds_the_variable(variable: LocalVariableAtCursor, target: ast.Name) -> bool:
    module = variable.context.bindings.module_of_file(variable.file.path)
    return any(
        occurrence.symbol == variable.symbol
        for occurrence in module.occurrences_of_node(target)
    )


def _reads_reached_only_by(
    variable: LocalVariableAtCursor, assignment: ast.Assign, function: ast.AST
) -> list[Occurrence]:
    """The reads to rename; refuses when the assignment's value might reach any other use, or another value them."""
    file = variable.file
    between, next_assignment = _next_assignment_in_block(variable, assignment)
    region_start = file.end_offset(assignment)
    if next_assignment is not None:
        region_end = file.end_offset(next_assignment.value)
    elif between:
        region_end = file.end_offset(between[-1])
    else:
        region_end = region_start
    leaves_the_function = next_assignment is None and _always_leaves_the_function(
        between
    )
    is_in_try_or_with = any(
        isinstance(ancestor, _EXCEPTION_CATCHING_NODES)
        for ancestor, _ in _ancestors_within_function(variable, assignment, function)
    )
    renamed: list[Occurrence] = []
    kept: list[Occurrence] = []
    for occurrence in variable.all_occurrences():
        location = file.location_of_offsets(
            occurrence.start_offset, occurrence.end_offset
        )
        if occurrence.scope is not variable.occurrence.scope or occurrence.alternatives:
            raise RefusalError(
                SplitVariableCodes.VARIABLE_USED_IN_NESTED_SCOPE,
                "A nested function, lambda, class, or comprehension uses the variable, and could run at any time.",
                location,
            )
        if occurrence is variable.occurrence:
            continue
        if (
            next_assignment is not None
            and occurrence.node is next_assignment.targets[0]
        ):
            kept.append(occurrence)
            continue
        if region_start <= occurrence.start_offset < region_end:
            if occurrence.role is not OccurrenceRole.READ:
                raise RefusalError(
                    SplitVariableCodes.VARIABLE_CHANGED_BEFORE_NEXT_ASSIGNMENT,
                    "The variable is assigned or deleted here, after the assignment and before the next "
                    "`name = value` in the same block, so later reads might not see the assigned value.",
                    location,
                )
            _check_source_text_is_not_observed(variable, occurrence)
            renamed.append(occurrence)
        elif occurrence.start_offset < file.start_offset(assignment):
            kept.append(occurrence)
        elif occurrence.start_offset < region_start:
            kept.append(
                occurrence
            )  # in the assignment's own value, which runs before it binds
        elif (
            next_assignment is not None or leaves_the_function
        ) and not is_in_try_or_with:
            kept.append(occurrence)
        else:
            raise RefusalError(
                SplitVariableCodes.VALUE_MAY_REACH_OTHER_USES,
                _why_value_may_reach(
                    next_assignment is not None or leaves_the_function
                ),
                location,
            )
    if renamed:
        _check_no_generator_expression_assigns_it(variable, kept, region_end)
    if kept and not any(
        o.role in BINDING_ROLES or o.role is OccurrenceRole.DELETE for o in kept
    ):
        raise RefusalError(
            SplitVariableCodes.VARIABLE_WOULD_STOP_BEING_LOCAL,
            "The assignment is the variable's only binding, so its other uses would look up a global or builtin "
            "after the split.",
            file.location_of_offsets(kept[0].start_offset, kept[0].end_offset),
        )
    return renamed


def _check_no_generator_expression_assigns_it(
    variable: LocalVariableAtCursor, kept: list[Occurrence], region_end: int
) -> None:
    file = variable.file
    for occurrence in kept:
        if occurrence.start_offset < region_end and is_in_generator_expression(
            occurrence.node, lambda node: variable.context.parents.of(file, node)
        ):
            raise RefusalError(
                SplitVariableCodes.VARIABLE_CHANGED_BEFORE_NEXT_ASSIGNMENT,
                "A generator expression assigns the variable whenever it goes on, which could be after the assignment "
                "and before a read that would be renamed.",
                file.location_of_offsets(
                    occurrence.start_offset, occurrence.end_offset
                ),
            )


def _always_leaves_the_function(statements: list[ast.stmt]) -> bool:
    """Outside a `try` or `with` statement and a loop: whether no code after the statements runs."""
    if not statements:
        return False
    last = statements[-1]
    if isinstance(last, ast.If):
        return _always_leaves_the_function(last.body) and _always_leaves_the_function(
            last.orelse
        )
    return isinstance(last, (ast.Return, ast.Raise))


def _why_value_may_reach(has_next_assignment: bool) -> str:
    if has_next_assignment:
        return (
            "This use is after the next assignment, or after a block that ends with `return` or `raise`, but the "
            "assignment is inside a `try` or `with` statement, so an exception could lead to this use while the "
            "variable still has the assigned value."
        )
    return (
        "This use is after the end of the assignment's block, where the assigned value might still be the "
        "variable's value. Split at an assignment that is followed by another `name = value` in the same block."
    )


def _check_source_text_is_not_observed(
    variable: LocalVariableAtCursor, occurrence: Occurrence
) -> None:
    """An f-string `=` field prints the expression's source text, and a template string keeps it."""
    file = variable.file
    node = occurrence.node
    for ancestor, _ in _ancestors_within_function(variable, node, None):
        if isinstance(ancestor, ast.stmt):
            return
        is_debug_field = isinstance(
            ancestor, ast.FormattedValue
        ) and _is_followed_by_equals(file, ancestor.value)
        if is_debug_field or isinstance(ancestor, _INTERPOLATION_NODES):
            raise RefusalError(
                SplitVariableCodes.STRING_NAMES_SYMBOL,
                "The read is in an f-string `=` field or a template string, which would show the new name.",
                file.location_of_node(ancestor),
            )


def _is_followed_by_equals(file: SourceFile, value: ast.expr) -> bool:
    position = end_of_closing_parentheses_and_comments(
        file.text, file.end_offset(value)
    )
    return file.text.startswith("=", position)


DESCRIPTOR = RefactoringDescriptor(
    name="split-variable",
    help="give one assignment of a variable, and the reads that only it reaches, a new name",
    location_kind=AtCursor(),
    request_class=SplitVariableRequest,
    run=split_variable,
    request_from_options=lambda location, options: SplitVariableRequest(
        location.file,
        location.start,
        required_name(options, "newName"),
        location.selection_pattern,
    ),
    add_command_line_options=lambda command: command.add_argument(
        "--new-name", required=True
    ),
    request_from_command_line=lambda location, arguments: SplitVariableRequest(
        location.file, location.start, arguments.new_name, location.selection_pattern
    ),
)
