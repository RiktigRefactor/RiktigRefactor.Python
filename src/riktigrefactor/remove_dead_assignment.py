"""Remove Dead Assignment: deletes `name = value` when the variable is never read and the value does nothing.

See docs/remove-dead-assignment.md.
"""

import ast

from riktigrefactor.local_variables import (
    LocalVariableAtCursor,
    assignment_to_only_this_name,
    edit_removing_statement,
    local_variable_at,
)
from riktigrefactor.protocol import (
    RefusalError,
    RemoveDeadAssignmentRequest,
    Result,
    Success,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import OccurrenceRole
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import Workspace


class RemoveDeadAssignmentCodes:
    """The refusal codes of Remove Dead Assignment (see refusal-codes.md)."""

    NOT_A_SIMPLE_ASSIGNMENT = "not-a-simple-assignment"
    VARIABLE_IS_USED = "variable-is-used"
    VALUE_MAY_HAVE_EFFECTS = "value-may-have-effects"


@experimental_refactoring
def remove_dead_assignment(
    request: RemoveDeadAssignmentRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    code = RemoveDeadAssignmentCodes.NOT_A_SIMPLE_ASSIGNMENT
    variable = local_variable_at(workspace, request.file, request.position, code)
    statement = assignment_to_only_this_name(variable, variable.occurrence)
    if statement is None:
        raise RefusalError(
            code,
            "The cursor is not on the target of an assignment of the form `name = value`.",
        )
    if any(
        occurrence.role is not OccurrenceRole.WRITE
        for occurrence in variable.all_occurrences()
    ):
        raise RefusalError(
            RemoveDeadAssignmentCodes.VARIABLE_IS_USED,
            "The variable is read, deleted, or declared somewhere, so the assignment may matter.",
        )
    if not _evaluating_does_nothing(variable, statement.value):
        raise RefusalError(
            RemoveDeadAssignmentCodes.VALUE_MAY_HAVE_EFFECTS,
            "Evaluating the assigned value may do something, such as call a function or raise.",
            variable.file.location_of_node(statement.value),
        )
    edits = (edit_removing_statement(variable, statement, code),)
    verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    return Success(workspace.root_text, edits)


def _evaluating_does_nothing(variable: LocalVariableAtCursor, value: ast.expr) -> bool:
    if isinstance(value, (ast.List, ast.Tuple)):
        return all(
            _evaluating_does_nothing(variable, element) for element in value.elts
        )
    if isinstance(value, ast.Set):
        return all(isinstance(element, ast.Constant) for element in value.elts)
    if isinstance(value, ast.Dict):
        return all(isinstance(key, ast.Constant) for key in value.keys) and all(
            _evaluating_does_nothing(variable, item) for item in value.values
        )
    if isinstance(value, ast.Name):
        return _is_parameter_that_stays_bound(variable, value)
    return isinstance(value, ast.Constant)


def _is_parameter_that_stays_bound(
    variable: LocalVariableAtCursor, name: ast.Name
) -> bool:
    bindings = variable.context.bindings
    module = bindings.module_of_file(variable.file.path)
    symbol = module.occurrences_of_node(name)[0].symbol
    roles = {occurrence.role for occurrence in bindings.occurrences_of(symbol)}
    return OccurrenceRole.PARAMETER in roles and OccurrenceRole.DELETE not in roles


DESCRIPTOR = RefactoringDescriptor(
    name="remove-dead-assignment",
    help="delete an assignment to a variable that is never read",
    location_kind=AtCursor(),
    request_class=RemoveDeadAssignmentRequest,
    run=remove_dead_assignment,
)
