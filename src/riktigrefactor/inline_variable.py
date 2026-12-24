"""Inline Variable: replaces each use of a variable that is assigned once with its value, and deletes the assignment.

See docs/inline-variable.md.
"""

from __future__ import annotations

import ast

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.extract_variable import extract_variable
from riktigrefactor.local_variables import (
    LocalVariableAtCursor,
    assignment_to_only_this_name,
    block_containing,
    edit_removing_statement,
    local_variable_at,
)
from riktigrefactor.protocol import (
    ExtractVariableRequest,
    InlineVariableRequest,
    RefusalError,
    Result,
    Success,
    TextEdit,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import Occurrence, OccurrenceRole
from riktigrefactor.source_statements import is_fully_parenthesized
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import Workspace


class InlineVariableCodes:
    """The refusal codes of Inline Variable (see refusal-codes.md)."""

    NOT_ASSIGNED_ONCE = "not-assigned-once"
    VALUE_NOT_INLINABLE = "value-not-inlinable"
    USE_NOT_INLINABLE = "use-not-inlinable"


_STRING_WITH_SOURCE_TEXT_NODES = tuple(
    getattr(ast, name) for name in ("JoinedStr", "TemplateStr") if hasattr(ast, name)
)


@experimental_refactoring
def inline_variable(request: InlineVariableRequest, workspace: Workspace) -> Result:
    check_selection_pattern(request, workspace)
    code = InlineVariableCodes.NOT_ASSIGNED_ONCE
    variable = local_variable_at(workspace, request.file, request.position, code)
    statement, assigned, uses = _only_assignment_and_uses(variable)
    replaces_a_whole_value = _is_only_use_evaluated_first_in_next_statement(
        variable, statement, uses
    )
    if not replaces_a_whole_value:
        inlined = _inlined_where_extract_variable_would_undo_it(
            variable, statement, uses
        )
        if inlined is not None:
            return Success(workspace.root_text, inlined)
        _check_value(variable, statement.value, assigned, uses)
    _check_uses_follow_the_assignment(variable, statement, uses)
    edits = _edits(variable, statement, uses, replaces_a_whole_value)
    verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    return Success(workspace.root_text, tuple(edits))


def _edits(
    variable: LocalVariableAtCursor,
    statement: ast.Assign,
    uses: list[Occurrence],
    replaces_a_whole_value: bool,
) -> list[TextEdit]:
    edits = [
        edit_removing_statement(
            variable, statement, InlineVariableCodes.NOT_ASSIGNED_ONCE
        )
    ]
    for use in uses:
        replacement = _value_text_for(
            variable, statement.value, use, replaces_a_whole_value
        )
        edits.append(
            variable.context.workspace.edit(
                use.file, use.start_offset, use.end_offset, replacement
            )
        )
    return sorted(edits, key=lambda edit: (edit.start.line, edit.start.column))


def _inlined_where_extract_variable_would_undo_it(
    variable: LocalVariableAtCursor, statement: ast.Assign, uses: list[Occurrence]
) -> tuple[TextEdit, ...] | None:
    """The edits when Extract Variable accepts the value in its new place, and gives the original program back.

    Extract Variable proves that the program keeps its behavior when the value is evaluated before the statement, so the
    two programs behave the same, in either direction.
    """
    block = block_containing(variable, statement)
    following = block[block.index(statement) + 1 :][:1]
    file = variable.file
    if len(uses) != 1 or not any(
        file.start_offset(next_statement)
        <= uses[0].start_offset
        < file.end_offset(next_statement)
        for next_statement in following
    ):
        return None
    workspace = variable.context.workspace
    try:
        edits = _edits(variable, statement, uses, replaces_a_whole_value=False)
        inlined = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    except RefusalError:
        return None
    removal, replacement = workspace.edit_spans(edits)[file.path]
    start = (
        replacement.start_offset
        + len(removal.new_text)
        - (removal.end_offset - removal.start_offset)
    )
    inlined_file = inlined.file(file.path)
    request = ExtractVariableRequest(
        file.path,
        inlined_file.position_of_offset(start),
        inlined_file.position_of_offset(start + len(replacement.new_text)),
        uses[0].source_name,
        experimental=True,
    )
    result = extract_variable(request, inlined)
    if not isinstance(result, Success):
        return None
    restored = inlined.with_texts(inlined.apply_edits(result.edits)).file(file.path)
    if syntax_trees.dump(restored.tree) != syntax_trees.dump(file.tree):
        return None
    return tuple(edits)


def _only_assignment_and_uses(
    variable: LocalVariableAtCursor,
) -> tuple[ast.Assign, Occurrence, list[Occurrence]]:
    writes: list[Occurrence] = []
    uses: list[Occurrence] = []
    for occurrence in variable.all_occurrences():
        if occurrence.role is OccurrenceRole.READ and not occurrence.alternatives:
            uses.append(occurrence)
        else:
            writes.append(occurrence)
    if len(writes) == 1 and writes[0].role is OccurrenceRole.WRITE:
        statement = assignment_to_only_this_name(variable, writes[0])
        if statement is not None:
            return statement, writes[0], uses
    raise RefusalError(
        InlineVariableCodes.NOT_ASSIGNED_ONCE,
        "The variable is not bound exactly once, by `name = value`, with every other use a plain read.",
    )


def _is_only_use_evaluated_first_in_next_statement(
    variable: LocalVariableAtCursor, statement: ast.Assign, uses: list[Occurrence]
) -> bool:
    """Whether the use is all of `return name` or the value of `other = name`, so nothing runs in between."""
    if len(uses) != 1:
        return False
    block = block_containing(variable, statement)
    following = block[block.index(statement) + 1 :][:1]
    for next_statement in following:
        if isinstance(next_statement, ast.Return):
            return next_statement.value is uses[0].node
        if isinstance(next_statement, ast.Assign):
            targets_are_plain_names = all(
                isinstance(target, ast.Name) for target in next_statement.targets
            )
            return targets_are_plain_names and next_statement.value is uses[0].node
    return False


def _is_constant(value: ast.expr) -> bool:
    if isinstance(value, ast.Tuple):
        return all(_is_constant(element) for element in value.elts)
    if isinstance(value, ast.UnaryOp) and isinstance(value.op, (ast.UAdd, ast.USub)):
        return isinstance(value.operand, ast.Constant) and type(
            value.operand.value
        ) in (int, float, complex)
    return isinstance(value, ast.Constant)


def _check_value(
    variable: LocalVariableAtCursor,
    value: ast.expr,
    assigned: Occurrence,
    uses: list[Occurrence],
) -> None:
    """A constant is the same wherever it is written; so is a parameter that is never rebound, in the same scope."""
    if _is_constant(value):
        return
    if isinstance(value, ast.Name):
        bindings = variable.context.bindings
        symbol = (
            bindings.module_of_file(variable.file.path)
            .occurrences_of_node(value)[0]
            .symbol
        )
        roles = [
            occurrence.role for occurrence in bindings.binding_occurrences_of(symbol)
        ]
        is_deleted = any(
            o.role is OccurrenceRole.DELETE for o in bindings.occurrences_of(symbol)
        )
        if roles == [OccurrenceRole.PARAMETER] and not is_deleted:
            if all(use.scope is assigned.scope for use in uses):
                return
    raise RefusalError(
        InlineVariableCodes.VALUE_NOT_INLINABLE,
        "The value is not a constant, or a parameter that is never rebound and is used only in the same scope, so "
        "evaluating it at each use might differ. Any value can be inlined into a single use that is all of "
        "`return name` or `other = name` in the very next statement, and into a single use in the very next statement "
        "where Extract Variable could take it out again.",
        variable.file.location_of_node(value),
    )


def _check_uses_follow_the_assignment(
    variable: LocalVariableAtCursor, statement: ast.Assign, uses: list[Occurrence]
) -> None:
    """A use that is not in a later statement of the block might run before the assignment, and raise."""
    file = variable.file
    block_end = file.end_offset(block_containing(variable, statement)[-1])
    for use in uses:
        location = file.location_of_offsets(use.start_offset, use.end_offset)
        if not file.end_offset(statement) <= use.start_offset <= block_end:
            raise RefusalError(
                InlineVariableCodes.USE_NOT_INLINABLE,
                "This use is not in a later statement of the assignment's block, so the variable might not be "
                "assigned there.",
                location,
            )
        node = variable.context.parents.of(file, use.node)
        while node is not None:
            if isinstance(node, _STRING_WITH_SOURCE_TEXT_NODES):
                raise RefusalError(
                    InlineVariableCodes.USE_NOT_INLINABLE,
                    "The use is inside an f-string or template string.",
                    location,
                )
            node = variable.context.parents.of(file, node)


def _value_text_for(
    variable: LocalVariableAtCursor,
    value: ast.expr,
    use: Occurrence,
    replaces_a_whole_value: bool,
) -> str:
    file = variable.file
    text = file.text[file.start_offset(value) : file.end_offset(value)]
    is_atom = isinstance(value, (ast.Name, ast.Constant))
    is_number = isinstance(value, ast.Constant) and type(value.value) in (
        int,
        float,
        complex,
    )
    is_attribute_base = isinstance(
        variable.context.parents.of(file, use.node), ast.Attribute
    )
    breaks_the_line = not _is_the_same_without_parentheses(text, value)
    needs_parentheses_even_as_a_whole_value = isinstance(
        value, (newer_syntax.NamedExpr, ast.Yield, ast.YieldFrom)
    )
    if (
        replaces_a_whole_value
        and not breaks_the_line
        and not needs_parentheses_even_as_a_whole_value
    ):
        return text
    if (
        is_atom and not breaks_the_line and not (is_number and is_attribute_base)
    ) or is_fully_parenthesized(text):
        return text
    return f"({text})"


def _is_the_same_without_parentheses(text: str, value: ast.expr) -> bool:
    """Whether the text is the value by itself: line breaks in it are all inside brackets or strings."""
    if "\n" not in text and "\r" not in text:
        return True
    try:
        [statement] = syntax_trees.parse(f"_ = {text}\n").body
    except (SyntaxError, ValueError):
        return False
    return isinstance(statement, ast.Assign) and syntax_trees.dump(
        statement.value
    ) == syntax_trees.dump(value)


DESCRIPTOR = RefactoringDescriptor(
    name="inline-variable",
    help="replace a variable that is assigned once with its value",
    location_kind=AtCursor(),
    request_class=InlineVariableRequest,
    run=inline_variable,
)
