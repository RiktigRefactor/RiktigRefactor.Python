"""Return from Each Branch: `if c: name = a else: name = b` then `return name` becomes `return a` and `return b`.

See docs/return-from-each-branch.md.
"""

from __future__ import annotations

import ast

from riktigrefactor.local_variables import (
    LocalVariableAtCursor,
    assignment_to_only_this_name,
    block_containing,
    edit_removing_statement,
    local_variable_at,
)
from riktigrefactor.protocol import (
    RefusalError,
    Result,
    ReturnFromEachBranchRequest,
    Success,
    TextEdit,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.source_statements import is_fully_parenthesized, lines_of_statement
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import Workspace


class ReturnFromEachBranchCodes:
    """The refusal codes of Return from Each Branch (see refusal-codes.md)."""

    NOT_RETURNED_AFTER_IF = "not-returned-after-if"
    BRANCH_DOES_NOT_ASSIGN = "branch-does-not-assign"
    VARIABLE_USED_IN_NESTED_SCOPE = "variable-used-in-nested-scope"
    RETURN_INSIDE_TRY_OR_WITH = "return-inside-try-or-with"
    COMMENT_WOULD_BE_LOST = "comment-would-be-lost"


_STATEMENTS_THAT_RUN_CODE_AFTER_RETURN = tuple(
    getattr(ast, name)
    for name in ("Try", "TryStar", "With", "AsyncWith")
    if hasattr(ast, name)
)


@experimental_refactoring
def return_from_each_branch(
    request: ReturnFromEachBranchRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    code = ReturnFromEachBranchCodes.NOT_RETURNED_AFTER_IF
    variable = local_variable_at(workspace, request.file, request.position, code)
    if_statement, return_statement = _if_statement_and_return_at_cursor(variable)
    final_assignments = _final_assignment_of_each_branch(variable, if_statement)
    if assignment_to_only_this_name(variable, variable.occurrence) not in (
        None,
        *final_assignments,
    ):
        raise RefusalError(
            code,
            "The cursor is on an assignment that is not the last statement of a branch.",
        )
    _check_only_the_function_itself_uses_the_variable(variable)
    _check_nothing_runs_after_the_return(variable, if_statement)
    edits = [_edit_removing_return(variable, return_statement)]
    for assignment in final_assignments:
        edits.extend(_edits_turning_assignment_into_return(variable, assignment))
    edits.sort(key=lambda edit: (edit.start.line, edit.start.column))
    verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    return Success(workspace.root_text, tuple(edits))


def _is_return_of_variable(
    variable: LocalVariableAtCursor, statement: ast.stmt
) -> bool:
    if not (
        isinstance(statement, ast.Return) and isinstance(statement.value, ast.Name)
    ):
        return False
    module = variable.context.bindings.module_of_file(variable.file.path)
    occurrences = module.occurrences_of_node(statement.value)
    return (
        len(occurrences) == 1
        and occurrences[0].symbol == variable.symbol
        and not occurrences[0].alternatives
    )


def _is_elif(
    variable: LocalVariableAtCursor, statement: ast.If, parent: ast.AST | None
) -> bool:
    """Whether the statement is written `elif`, rather than as the only statement of an `else` block."""
    if not (isinstance(parent, ast.If) and parent.orelse == [statement]):
        return False
    return variable.file.text.startswith("elif", variable.file.start_offset(statement))


def _if_statement_and_return_at_cursor(
    variable: LocalVariableAtCursor,
) -> tuple[ast.If, ast.Return]:
    parents = variable.context.parents
    file = variable.file
    cursor_parent = parents.of(file, variable.occurrence.node)
    if isinstance(cursor_parent, ast.Return) and _is_return_of_variable(
        variable, cursor_parent
    ):
        block = block_containing(variable, cursor_parent)
        index = block.index(cursor_parent)
        if index > 0 and isinstance(block[index - 1], ast.If):
            return block[index - 1], cursor_parent
    assignment = assignment_to_only_this_name(variable, variable.occurrence)
    if assignment is not None:
        statement = parents.of(file, assignment)
        if isinstance(statement, ast.If):
            while _is_elif(variable, statement, parents.of(file, statement)):
                statement = parents.of(file, statement)
            block = block_containing(variable, statement)
            following = block[block.index(statement) + 1 :][:1]
            if following and _is_return_of_variable(variable, following[0]):
                return statement, following[0]
    raise RefusalError(
        ReturnFromEachBranchCodes.NOT_RETURNED_AFTER_IF,
        "The cursor is not on `return name` right after an `if` statement, or on the last assignment of a branch "
        "of such an `if` statement, for a local variable of a function.",
    )


def _final_assignment_of_each_branch(
    variable: LocalVariableAtCursor, if_statement: ast.If
) -> list[ast.Assign]:
    branches: list[list[ast.stmt]] = []
    statement = if_statement
    while True:
        branches.append(statement.body)
        if not statement.orelse:
            raise RefusalError(
                ReturnFromEachBranchCodes.BRANCH_DOES_NOT_ASSIGN,
                "The `if` statement has no `else`, so the variable might keep an earlier value.",
                variable.file.location_of_node(statement),
            )
        nested = statement.orelse[0]
        if isinstance(nested, ast.If) and _is_elif(variable, nested, statement):
            statement = nested
            continue
        branches.append(statement.orelse)
        break
    assignments = []
    module = variable.context.bindings.module_of_file(variable.file.path)
    for branch in branches:
        last = branch[-1]
        is_assignment = isinstance(last, ast.Assign) and len(last.targets) == 1
        is_assignment = is_assignment and isinstance(last.targets[0], ast.Name)
        if is_assignment:
            occurrences = module.occurrences_of_node(last.targets[0])
            is_assignment = (
                len(occurrences) == 1 and occurrences[0].symbol == variable.symbol
            )
        if not is_assignment:
            raise RefusalError(
                ReturnFromEachBranchCodes.BRANCH_DOES_NOT_ASSIGN,
                "This branch does not end with `name = value` for the variable.",
                variable.file.location_of_node(last),
            )
        assignments.append(last)
    return assignments


def _check_only_the_function_itself_uses_the_variable(
    variable: LocalVariableAtCursor,
) -> None:
    """A nested function, class, lambda, or comprehension could see the variable's value after the return."""
    for occurrence in variable.all_occurrences():
        if occurrence.scope.path != variable.symbol.scope or occurrence.alternatives:
            raise RefusalError(
                ReturnFromEachBranchCodes.VARIABLE_USED_IN_NESTED_SCOPE,
                "A nested function, class, lambda, or comprehension uses the variable, so it could see the value "
                "that the assignments would no longer store.",
                variable.file.location_of_offsets(
                    occurrence.start_offset, occurrence.end_offset
                ),
            )


def _check_nothing_runs_after_the_return(
    variable: LocalVariableAtCursor, if_statement: ast.If
) -> None:
    """A finally clause or a context manager's `__exit__` runs after `return` and could see the variable."""
    node = variable.context.parents.of(variable.file, if_statement)
    while node is not None and not isinstance(
        node, (ast.FunctionDef, ast.AsyncFunctionDef)
    ):
        if isinstance(node, _STATEMENTS_THAT_RUN_CODE_AFTER_RETURN):
            raise RefusalError(
                ReturnFromEachBranchCodes.RETURN_INSIDE_TRY_OR_WITH,
                "The `if` statement is inside a `try` or `with` statement, whose code runs after the return.",
                variable.file.location_of_node(node),
            )
        node = variable.context.parents.of(variable.file, node)


def _edit_removing_return(
    variable: LocalVariableAtCursor, return_statement: ast.Return
) -> TextEdit:
    start, end = lines_of_statement(variable.file, return_statement)
    if "#" in variable.file.text[start:end]:
        raise RefusalError(
            ReturnFromEachBranchCodes.COMMENT_WOULD_BE_LOST,
            "The `return` statement has a comment, which removing it would lose.",
            variable.file.location_of_node(return_statement),
        )
    return edit_removing_statement(
        variable, return_statement, ReturnFromEachBranchCodes.NOT_RETURNED_AFTER_IF
    )


def _edits_turning_assignment_into_return(
    variable: LocalVariableAtCursor, assignment: ast.Assign
) -> list[TextEdit]:
    """Replaces `name =` with `return`, keeping the value's text and anything between `=` and the value."""
    file = variable.file
    workspace = variable.context.workspace
    value_start = file.start_offset(assignment.value)
    value_end = file.end_offset(assignment.value)
    equals_sign = file.text.index(
        "=", file.end_offset(assignment.targets[0]), value_start
    )
    after_equals_sign = equals_sign + 1
    keyword = "return"
    if file.text[after_equals_sign] not in " \t":
        keyword = "return "
    edits = [
        workspace.edit(
            file.path, file.start_offset(assignment), after_equals_sign, keyword
        )
    ]
    rest_of_statement = file.text[
        after_equals_sign : file.end_offset(assignment)
    ].strip()
    needs_parentheses = isinstance(assignment.value, (ast.Yield, ast.YieldFrom))
    if needs_parentheses and not is_fully_parenthesized(rest_of_statement):
        edits.append(workspace.edit(file.path, value_start, value_start, "("))
        edits.append(workspace.edit(file.path, value_end, value_end, ")"))
    return edits


DESCRIPTOR = RefactoringDescriptor(
    name="return-from-each-branch",
    help="return the value from each branch instead of assigning a variable",
    location_kind=AtCursor(),
    request_class=ReturnFromEachBranchRequest,
    run=return_from_each_branch,
)
