"""Remove Empty Conditional: deletes an `if` whose branches hold only `pass`, or the clauses at its end that do.

See docs/remove-empty-conditional.md.
"""

from __future__ import annotations

import argparse
import ast

from riktigrefactor import syntax_trees
from riktigrefactor.collapse_else_if import offset_of_else
from riktigrefactor.conditions_on_locals import (
    ConditionsOnLocals,
    add_options_that_assume_plain_values,
    local_test,
    not_supported,
    tests_in,
)
from riktigrefactor.dropped_code import (
    check_docstring_stays,
    check_enclosing_code_stays,
    check_scopes_stay,
)
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.extract_variable import FEWER_EVALUATIONS_WARNING
from riktigrefactor.if_chains import block_containing, is_elif
from riktigrefactor.if_headers import header_of, if_keyword_at
from riktigrefactor.matching_nodes import MatchingNodes
from riktigrefactor.protocol import (
    ALLOW_CUSTOM_EQUALITY_OPTION,
    ALLOW_FEWER_EVALUATIONS_OPTION,
    ALLOW_UNPROVEN_BOOLEAN_OPTION,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    RemoveEmptyConditionalRequest,
    Result,
    Success,
    experimental_refactoring,
    true_or_false_option,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.reindentation import LayoutError
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import analyze_workspace
from riktigrefactor.source_statements import (
    lines_of_statement,
    newline_of,
    parent_map,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class RemoveEmptyConditionalCodes:
    """The refusal codes of Remove Empty Conditional (see refusal-codes.md)."""

    NOT_AN_IF_STATEMENT = "not-an-if-statement"
    BRANCH_NOT_EMPTY = "branch-not-empty"
    LAYOUT_NOT_SUPPORTED = "if-layout-not-supported"


@experimental_refactoring
def remove_empty_conditional(
    request: RemoveEmptyConditionalRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    parents = parent_map(file.tree)
    offset = file.offset_of_position(request.position)
    clause = if_keyword_at(file, offset)
    owner: ast.If | None
    if clause is None:
        owner = _if_whose_else_is_at(file, offset)
        dropped_clauses: list[ast.If] = []
        _check_holds_only_pass(file, owner.orelse)
    else:
        parent = parents[id(clause)]
        owner = None
        if isinstance(parent, ast.If) and is_elif(file, clause, parent):
            owner = parent
        dropped_clauses = _empty_clauses(file, clause)
    try:
        start, end, new_text = _replacement(file, parents, owner, clause)
    except LayoutError as error:
        raise RefusalError(
            RemoveEmptyConditionalCodes.LAYOUT_NOT_SUPPORTED,
            str(error),
            file.location_of_node(clause or owner),
        ) from None
    warnings = _check_evaluations(workspace, file, dropped_clauses, request)
    edits = (workspace.edit(file.path, start, end, new_text),)
    new_file_text = workspace.apply_edits(edits)[file.path]
    expected = _expected_tree(file, parents, owner, clause)
    if dropped_clauses:
        check_scopes_stay(
            workspace.target,
            file,
            new_file_text,
            [dropped.test for dropped in dropped_clauses],
        )
        check_enclosing_code_stays(
            workspace.target, file, parents, dropped_clauses[0], new_file_text
        )
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    if syntax_trees.dump(expected) != syntax_trees.dump(
        new_workspace.file(file.path).tree
    ):
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "The new code is not the original without the empty branches.",
        )
    return Success(workspace.root_text, edits, tuple(warnings))


def _if_whose_else_is_at(file: SourceFile, offset: int) -> ast.If:
    for node in ast.walk(file.tree):
        if (
            isinstance(node, ast.If)
            and node.orelse
            and not is_elif(file, node.orelse[0], node)
        ):
            start = offset_of_else(file, node)
            if start <= offset <= start + len("else"):
                return node
    raise RefusalError(
        RemoveEmptyConditionalCodes.NOT_AN_IF_STATEMENT,
        "The cursor is not on the `if`, `elif`, or `else` of an if statement.",
    )


def _empty_clauses(file: SourceFile, clause: ast.If) -> list[ast.If]:
    """The clause and the `elif` clauses after it; refuses unless every branch holds only `pass`."""
    clauses = [clause]
    while True:
        last = clauses[-1]
        _check_holds_only_pass(file, last.body)
        if not (last.orelse and is_elif(file, last.orelse[0], last)):
            _check_holds_only_pass(file, last.orelse)
            return clauses
        clauses.append(last.orelse[0])


def _check_holds_only_pass(file: SourceFile, block: list[ast.stmt]) -> None:
    for statement in block:
        if not isinstance(statement, ast.Pass):
            raise RefusalError(
                RemoveEmptyConditionalCodes.BRANCH_NOT_EMPTY,
                "A branch from the cursor on holds something other than `pass`.",
                file.location_of_node(statement),
            )


def _replacement(
    file: SourceFile,
    parents: dict[int, ast.AST],
    owner: ast.If | None,
    clause: ast.If | None,
) -> tuple[int, int, str]:
    """The offsets of the lines to replace, and what takes their place."""
    if clause is None:
        assert owner is not None
        header_of(file, owner)
        line = file.position_of_offset(offset_of_else(file, owner)).line
        return file.line_start_offset(line), lines_of_statement(file, owner)[1], ""
    header = header_of(file, clause)
    start, end = lines_of_statement(file, clause)
    is_only_statement = (
        owner is None
        and len(block_containing(parents[id(clause)], clause)) == 1
        and not isinstance(parents[id(clause)], ast.Module)
    )
    if not is_only_statement:
        return start, end, ""
    line_end = newline_of(file.text) if file.text[:end].endswith(("\n", "\r")) else ""
    return start, end, f"{header.indentation}pass{line_end}"


def _expected_tree(
    file: SourceFile,
    parents: dict[int, ast.AST],
    owner: ast.If | None,
    clause: ast.If | None,
) -> ast.Module:
    copies = MatchingNodes()
    expected = copies.add_copy_of(file.tree)
    if owner is not None:
        copies.of(owner).orelse = []
        return expected
    assert clause is not None
    parent = parents[id(clause)]
    expected_parent = copies.of(parent)
    expected_clause = copies.of(clause)
    block = block_containing(expected_parent, expected_clause)
    position = next(i for i, item in enumerate(block) if item is expected_clause)
    is_only_statement = len(block) == 1 and not isinstance(parent, ast.Module)
    block[position : position + 1] = [ast.Pass()] if is_only_statement else []
    check_docstring_stays(file, clause, parent, expected_parent)
    return expected


def _check_evaluations(
    workspace: Workspace,
    file: SourceFile,
    dropped_clauses: list[ast.If],
    request: RemoveEmptyConditionalRequest,
) -> list[RefactoringWarning]:
    """Refuses unless evaluating the conditions does nothing, or the caller accepts that they are not evaluated."""
    if not dropped_clauses:
        return []
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    warnings: list[RefactoringWarning] = []
    for clause in dropped_clauses:
        conditions = ConditionsOnLocals(
            context, file, request.allow_custom_equality, request.allow_unproven_boolean
        )
        try:
            for node in tests_in(clause.test):
                test = local_test(node)
                if test is None:
                    raise not_supported(file.location_of_node(node))
                conditions.check_has_no_effect(test)
                conditions.check_is_bound(test)
        except RefusalError as refusal:
            if not request.allow_fewer_evaluations:
                raise RefusalError(
                    refusal.code,
                    refusal.message,
                    refusal.location,
                    f"{refusal.suggestion or ''} To remove the condition whatever evaluating it does, set the option "
                    f"{ALLOW_FEWER_EVALUATIONS_OPTION}, which can change behavior.".strip(),
                ) from None
            warnings.append(
                RefactoringWarning(
                    FEWER_EVALUATIONS_WARNING,
                    "This condition is no longer evaluated, so what evaluating it did, such as raise or call a "
                    "method, no longer happens.",
                    file.location_of_node(clause.test),
                )
            )
        else:
            warnings += conditions.warnings
    return warnings


def _add_options(command: argparse.ArgumentParser) -> None:
    add_options_that_assume_plain_values(command)
    command.add_argument(
        "--allow-fewer-evaluations",
        action="store_true",
        help="remove a condition whatever evaluating it does, such as raise; this can change behavior",
    )


DESCRIPTOR = RefactoringDescriptor(
    name="remove-empty-conditional",
    help="delete an if whose branches hold only pass, or its last clauses that do",
    location_kind=AtCursor(),
    request_class=RemoveEmptyConditionalRequest,
    run=remove_empty_conditional,
    request_from_options=lambda location, options: RemoveEmptyConditionalRequest(
        location.file,
        location.start,
        true_or_false_option(options, ALLOW_CUSTOM_EQUALITY_OPTION),
        true_or_false_option(options, ALLOW_UNPROVEN_BOOLEAN_OPTION),
        true_or_false_option(options, ALLOW_FEWER_EVALUATIONS_OPTION),
        location.selection_pattern,
    ),
    add_command_line_options=_add_options,
    request_from_command_line=lambda location, arguments: RemoveEmptyConditionalRequest(
        location.file,
        location.start,
        arguments.allow_custom_equality,
        arguments.allow_unproven_boolean,
        arguments.allow_fewer_evaluations,
        location.selection_pattern,
    ),
)
