"""Move Statement into Branches: the statement right after an `if`/`elif`/`else` chain moves to the end of each branch
that can reach it.

See docs/move-statement-into-branches.md.
"""

from __future__ import annotations

import ast
import copy

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.if_chains import (
    JUMPS,
    LAYOUT_NOT_SUPPORTED,
    STATEMENT_NOT_MOVABLE,
    block_containing,
    branches_of,
    branches_of_new_if,
    check_layout,
    check_statement_can_move,
    links_of_chain,
    name_bindings,
    offsets_after,
    verify_restructured_tree,
)
from riktigrefactor.protocol import (
    MoveStatementIntoBranchesRequest,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.reindentation import (
    LayoutError,
    end_of_lines,
    indentation_of,
    reindented_lines,
)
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


class MoveStatementIntoBranchesCodes:
    """The refusal codes of Move Statement into Branches (see refusal-codes.md)."""

    NOT_AFTER_AN_IF = "not-after-an-if"
    NO_BRANCH_REACHES_THE_STATEMENT = "no-branch-reaches-the-statement"


@experimental_refactoring
def move_statement_into_branches(
    request: MoveStatementIntoBranchesRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    statement, if_statement = _statement_after_an_if_at(
        context, file, file.offset_of_position(request.position)
    )
    links = links_of_chain(file, if_statement)
    branches = branches_of(links)
    receiving = [
        index
        for index, branch in enumerate(branches)
        if not isinstance(branch[-1], JUMPS)
    ]
    if not receiving:
        raise RefusalError(
            MoveStatementIntoBranchesCodes.NO_BRANCH_REACHES_THE_STATEMENT,
            "Every branch ends with return, raise, break, or continue, so the statement never runs.",
            file.location_of_node(statement),
        )
    check_statement_can_move(context, file, statement)
    _check_no_declaration_after_a_copy(
        context, file, if_statement, statement, branches[receiving[0]]
    )
    try:
        check_layout(file, if_statement, branches)
        edits = _edits(
            file,
            workspace,
            if_statement,
            statement,
            [branches[index] for index in receiving],
        )
    except LayoutError as error:
        raise RefusalError(
            LAYOUT_NOT_SUPPORTED, str(error), file.location_of_node(statement)
        ) from None
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    new_file = new_workspace.file(file.path)

    def move_into_branches(
        block: list[ast.stmt], index: int, expected_branches: list[list[ast.stmt]]
    ) -> None:
        moved = block.pop(index + 1)
        for position in receiving:
            if _is_only_a_pass_line(file, branches[position]):
                expected_branches[position].clear()
            expected_branches[position].append(copy.deepcopy(moved))

    new_if, _ = verify_restructured_tree(
        file, new_file, if_statement, move_into_branches, len(links) - 1
    )
    expected_bindings = name_bindings(
        context.bindings, file, statement, offsets_after(workspace, edits, file)
    )
    new_bindings = analyze_workspace(new_workspace)
    new_branches = branches_of_new_if(new_if, len(links) - 1)
    for position in receiving:
        if (
            name_bindings(new_bindings, new_file, new_branches[position][-1])
            != expected_bindings
        ):
            raise RefusalError(
                RefusalCodes.INTERNAL_VERIFICATION_FAILED,
                "The names of a copy of the statement bind to other symbols.",
            )
    return Success(workspace.root_text, edits)


def _check_no_declaration_after_a_copy(
    context: AnalyzedWorkspace,
    file: SourceFile,
    if_statement: ast.If,
    statement: ast.stmt,
    first_receiving_branch: list[ast.stmt],
) -> None:
    """Refuses when a copy would use a name before its `global` or `nonlocal` declaration."""
    names_in_statement = {
        source_name
        for _, source_name, _, _ in name_bindings(context.bindings, file, statement)
    }
    first_copy_offset = file.end_offset(first_receiving_branch[-1])
    for node in ast.walk(if_statement):
        if (
            not isinstance(node, (ast.Global, ast.Nonlocal))
            or file.start_offset(node) < first_copy_offset
        ):
            continue
        if names_in_statement.intersection(node.names):
            raise RefusalError(
                STATEMENT_NOT_MOVABLE,
                "A later branch declares global or nonlocal a name that the statement uses, so an earlier copy "
                "would use the name before its declaration.",
                file.location_of_node(node),
            )


def _statement_after_an_if_at(
    context: AnalyzedWorkspace, file: SourceFile, offset: int
) -> tuple[ast.stmt, ast.If]:
    """The innermost statement that holds the cursor, and the `if` statement right before it in its block."""
    found = None
    for node in ast.walk(file.tree):
        if isinstance(node, ast.stmt) and statement_start(
            file, node
        ) <= offset < file.end_offset(node):
            if found is None or statement_start(file, node) >= statement_start(
                file, found
            ):
                found = node
    if found is not None:
        parent = context.parents.of(file, found)
        if parent is not None:
            block = block_containing(parent, found)
            index = block.index(found)
            before = block[index - 1] if index > 0 else None
            if isinstance(before, ast.If):
                return found, before
    raise RefusalError(
        MoveStatementIntoBranchesCodes.NOT_AFTER_AN_IF,
        "The cursor is not on a statement that comes right after an if statement in the same block.",
    )


def _is_only_a_pass_line(file: SourceFile, branch: list[ast.stmt]) -> bool:
    """Whether the branch is only `pass`, on a line without a comment, which the copy can replace."""
    if len(branch) != 1 or not isinstance(branch[0], ast.Pass):
        return False
    line = branch[0].lineno
    text = file.text[file.line_start_offset(line) : file.line_text_end_offset(line)]
    return text.strip() == "pass"


def _edits(
    file: SourceFile,
    workspace: Workspace,
    if_statement: ast.If,
    statement: ast.stmt,
    receiving_branches: list[list[ast.stmt]],
) -> tuple[TextEdit, ...]:
    if not statement_fills_its_lines(file, statement):
        raise LayoutError("The statement shares a line with another statement.")
    outer = indentation_of(file, if_statement)
    if indentation_of(file, statement) != outer:
        raise LayoutError(
            "The statement and the if statement mix tabs and spaces in different ways."
        )
    first_line = file.position_of_offset(statement_start(file, statement)).line
    last_line = file.position_of_offset(file.end_offset(statement)).line
    removed_start, removed_end = lines_of_statement(file, statement)
    newline = newline_of(file.text)
    changes: list[tuple[int, int, str]] = []
    for branch in receiving_branches:
        inner = indentation_of(file, branch[0])
        last = branch[-1]
        last_end_line = file.position_of_offset(file.end_offset(last)).line
        copy_text = reindented_lines(
            file, [statement], first_line, last_line + 1, outer, inner
        )
        end = end_of_lines(file, last_end_line + 1)
        start = end
        if _is_only_a_pass_line(file, branch):
            start = file.line_start_offset(last.lineno)
        if not copy_text.endswith(("\n", "\r")):
            copy_text += newline
        changes.append((start, end, copy_text))
    if changes[-1][1] == removed_start:
        start, _, copy_text = changes.pop()
        changes.append((start, removed_end, copy_text))
    else:
        changes.append((removed_start, removed_end, ""))
    edits = [
        workspace.edit(file.path, start, end, text) for start, end, text in changes
    ]
    edits.sort(key=lambda edit: (edit.start.line, edit.start.column))
    return tuple(edits)


DESCRIPTOR = RefactoringDescriptor(
    name="move-statement-into-branches",
    help="move the statement after an if to the end of each branch",
    location_kind=AtCursor(),
    request_class=MoveStatementIntoBranchesRequest,
    run=move_statement_into_branches,
)
