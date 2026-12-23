"""Consolidate Duplicate Conditional Fragments: when every branch of an `if`/`elif`/`else` chain ends with the same
statement, one copy of it goes after the `if` instead.

See docs/consolidate-duplicate-conditional-fragments.md.
"""

from __future__ import annotations

import ast
import copy

from riktigrefactor import syntax_trees
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.if_chains import (
    LAYOUT_NOT_SUPPORTED,
    branches_of,
    check_statement_can_move,
    if_statement_at,
    links_of_chain,
    name_bindings,
    verify_restructured_tree,
)
from riktigrefactor.protocol import (
    ConsolidateDuplicateConditionalFragmentsRequest,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    returning_refusals,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.reindentation import LayoutError, indentation_of, reindented_lines
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import analyze_workspace
from riktigrefactor.source_statements import (
    lines_of_statement,
    newline_of,
    statement_fills_its_lines,
    statement_start,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class ConsolidateDuplicateConditionalFragmentsCodes:
    """The refusal codes of Consolidate Duplicate Conditional Fragments (see refusal-codes.md)."""

    NOT_AN_IF_STATEMENT = "not-an-if-statement"
    BRANCHES_END_DIFFERENTLY = "branches-end-differently"
    DUPLICATES_DIFFER_IN_TEXT = "duplicates-differ-in-text"


@returning_refusals
def consolidate_duplicate_conditional_fragments(
    request: ConsolidateDuplicateConditionalFragmentsRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    if_statement = if_statement_at(file, file.offset_of_position(request.position))
    if if_statement is None:
        raise RefusalError(
            ConsolidateDuplicateConditionalFragmentsCodes.NOT_AN_IF_STATEMENT,
            "The cursor is not on the `if` of an if statement (not an elif).",
        )
    links = links_of_chain(file, if_statement)
    branches = branches_of(links)
    duplicates = [branch[-1] for branch in branches]
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    _check_duplicates_are_the_same(context, file, duplicates)
    check_statement_can_move(context, file, duplicates[0])
    try:
        _check_duplicates_have_the_same_text(file, duplicates)
        edits = _edits(file, workspace, if_statement, branches)
    except LayoutError as error:
        raise RefusalError(
            LAYOUT_NOT_SUPPORTED, str(error), file.location_of_node(duplicates[-1])
        ) from None
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    new_file = new_workspace.file(file.path)

    def consolidate(
        block: list[ast.stmt], index: int, expected_branches: list[list[ast.stmt]]
    ) -> None:
        moved = copy.deepcopy(expected_branches[0][-1])
        for branch in expected_branches:
            del branch[-1]
            if not branch:
                branch.append(ast.Pass())
        block.insert(index + 1, moved)

    new_if, new_block = verify_restructured_tree(
        file, new_file, if_statement, consolidate, len(links) - 1
    )
    moved = new_block[new_block.index(new_if) + 1]
    if name_bindings(
        analyze_workspace(new_workspace), new_file, moved
    ) != name_bindings(context.bindings, file, duplicates[0]):
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "The names of the moved statement bind to other symbols.",
        )
    return Success(workspace.root_text, edits)


def _check_duplicates_are_the_same(
    context: AnalyzedWorkspace, file: SourceFile, duplicates: list[ast.stmt]
) -> None:
    first = duplicates[0]
    for other in duplicates[1:]:
        if syntax_trees.dump(other) != syntax_trees.dump(first):
            raise RefusalError(
                ConsolidateDuplicateConditionalFragmentsCodes.BRANCHES_END_DIFFERENTLY,
                "The branches do not all end with the same statement.",
                file.location_of_node(other),
            )
    expected_bindings = name_bindings(context.bindings, file, first)
    for other in duplicates[1:]:
        if name_bindings(context.bindings, file, other) != expected_bindings:
            raise RefusalError(
                ConsolidateDuplicateConditionalFragmentsCodes.BRANCHES_END_DIFFERENTLY,
                "The last statements of the branches look the same, but their names bind to different symbols.",
                file.location_of_node(other),
            )


def _check_duplicates_have_the_same_text(
    file: SourceFile, duplicates: list[ast.stmt]
) -> None:
    for duplicate in duplicates:
        if not statement_fills_its_lines(file, duplicate):
            raise RefusalError(
                LAYOUT_NOT_SUPPORTED,
                "The last statement of a branch shares a line with something else, such as the `if` header or "
                "another statement after a semicolon.",
                file.location_of_node(duplicate),
            )
    first_text = _text_without_indentation(file, duplicates[0])
    for other in duplicates[1:]:
        if _text_without_indentation(file, other) != first_text:
            raise RefusalError(
                ConsolidateDuplicateConditionalFragmentsCodes.DUPLICATES_DIFFER_IN_TEXT,
                "The last statements of the branches differ in their comments or layout, which keeping one copy "
                "would lose.",
                file.location_of_node(other),
            )


def _line_range(file: SourceFile, statement: ast.stmt) -> tuple[int, int]:
    return (
        file.position_of_offset(statement_start(file, statement)).line,
        file.position_of_offset(file.end_offset(statement)).line,
    )


def _text_without_indentation(file: SourceFile, statement: ast.stmt) -> str:
    first_line, last_line = _line_range(file, statement)
    text = reindented_lines(
        file,
        [statement],
        first_line,
        last_line + 1,
        indentation_of(file, statement),
        "",
    )
    return text.rstrip("\r\n")


def _edits(
    file: SourceFile,
    workspace: Workspace,
    if_statement: ast.If,
    branches: list[list[ast.stmt]],
) -> tuple[TextEdit, ...]:
    newline = newline_of(file.text)
    outer = indentation_of(file, if_statement)
    edits = []
    for position, branch in enumerate(branches):
        duplicate = branch[-1]
        inner = indentation_of(file, duplicate)
        if not (inner.startswith(outer) and len(inner) > len(outer)):
            raise RefusalError(
                LAYOUT_NOT_SUPPORTED,
                "The indentation of a branch does not extend the indentation of the if statement.",
                file.location_of_node(duplicate),
            )
        start, end = lines_of_statement(file, duplicate)
        replacement = ""
        if len(branch) == 1:
            replacement = inner + "pass" + newline
        if position == len(branches) - 1:
            first_line, last_line = _line_range(file, duplicate)
            moved_text = reindented_lines(
                file, [duplicate], first_line, last_line + 1, inner, outer
            )
            replacement += moved_text
        edits.append(workspace.edit(file.path, start, end, replacement))
    return tuple(edits)


DESCRIPTOR = RefactoringDescriptor(
    name="consolidate-duplicate-conditional-fragments",
    help="move the statement that every branch of an if ends with to after the if",
    location_kind=AtCursor(),
    request_class=ConsolidateDuplicateConditionalFragmentsRequest,
    run=consolidate_duplicate_conditional_fragments,
)
