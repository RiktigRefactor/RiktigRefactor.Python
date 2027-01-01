"""What Consolidate Duplicate Conditional Fragments and Move Statement into Branches share: the branches of an
`if`/`elif`/`else` chain, which statements may move between a branch and the code after the `if`, and the symbols
that the names of a statement bind to.
"""

from __future__ import annotations

import ast
import copy
from collections.abc import Callable
from typing import Tuple

from riktigrefactor import syntax_trees
from riktigrefactor.dynamic_access import AnalyzedWorkspace, is_in_function
from riktigrefactor.protocol import RefusalCodes, RefusalError, TextEdit
from riktigrefactor.reindentation import LayoutError, indentation_of
from riktigrefactor.semantics import OccurrenceRole, ScopeKey, Symbol, WorkspaceBindings
from riktigrefactor.source_statements import (
    continues_the_line_before,
    parent_map,
    statement_fills_its_lines,
    statement_start,
    statements_in_the_same_scope,
)
from riktigrefactor.verification import OffsetShifter
from riktigrefactor.workspace import SourceFile, Workspace

IF_HAS_NO_ELSE = "if-has-no-else"
STATEMENT_NOT_MOVABLE = "statement-not-movable"
LAYOUT_NOT_SUPPORTED = "if-layout-not-supported"

JUMPS = (ast.Return, ast.Raise, ast.Break, ast.Continue)

NameBinding = Tuple[OccurrenceRole, str, Symbol, Tuple[Symbol, ...]]


def is_elif(file: SourceFile, statement: ast.stmt, parent: ast.AST | None) -> bool:
    """Whether the statement is written `elif`, rather than as the only statement of an `else` block."""
    if not (isinstance(parent, ast.If) and parent.orelse == [statement]):
        return False
    return file.text.startswith("elif", file.start_offset(statement))


def links_of_chain(file: SourceFile, if_statement: ast.If) -> list[ast.If]:
    """The `if` and each `elif` of the chain, in order; refuses when the chain has no `else`."""
    links = [if_statement]
    while True:
        last = links[-1]
        if not last.orelse:
            raise RefusalError(
                IF_HAS_NO_ELSE,
                "The if statement has no else, so when no branch runs the statement would run (or not run) "
                "where it did not before.",
                file.location_of_node(if_statement),
            )
        nested = last.orelse[0]
        if not (isinstance(nested, ast.If) and is_elif(file, nested, last)):
            return links
        links.append(nested)


def branches_of(links: list[ast.If]) -> list[list[ast.stmt]]:
    """The blocks of the chain: each `if` or `elif` body, then the `else` block."""
    return [link.body for link in links] + [links[-1].orelse]


def if_statement_at(file: SourceFile, offset: int) -> ast.If | None:
    """The `if` statement (not an `elif`) whose `if` keyword holds the offset."""
    for node in ast.walk(file.tree):
        if isinstance(node, ast.If):
            start = file.start_offset(node)
            if start <= offset <= start + len("if") and file.text.startswith(
                "if", start
            ):
                return node
    return None


def innermost_if_with_header_at(file: SourceFile, offset: int) -> ast.If | None:
    """The innermost `if` statement or `elif` clause whose header (up to its body) holds the offset."""
    found = None
    for node in ast.walk(file.tree):
        if isinstance(node, ast.If) and file.start_offset(
            node
        ) <= offset < file.start_offset(node.body[0]):
            if found is None or file.start_offset(node) > file.start_offset(found):
                found = node
    return found


def block_containing(parent: ast.AST, statement: ast.stmt) -> list[ast.stmt]:
    for _, value in ast.iter_fields(parent):
        if isinstance(value, list) and any(item is statement for item in value):
            return value
    raise ValueError("the statement is not in a block of its parent")


def check_statement_can_move(
    context: AnalyzedWorkspace, file: SourceFile, statement: ast.stmt
) -> None:
    """Refuses declarations whose meaning depends on where they are written."""
    annotations_are_recorded = not is_in_function(context, file, statement)
    for inner in statements_in_the_same_scope([statement]):
        if isinstance(inner, (ast.Global, ast.Nonlocal)):
            raise RefusalError(
                STATEMENT_NOT_MOVABLE,
                "The statement has a global or nonlocal declaration, which applies to the whole scope and must come "
                "before every use of the name.",
                file.location_of_node(inner),
            )
        if isinstance(inner, ast.AnnAssign) and annotations_are_recorded:
            raise RefusalError(
                STATEMENT_NOT_MOVABLE,
                "The statement is an annotated assignment outside a function, whose annotation is recorded "
                "differently when it is inside an if statement.",
                file.location_of_node(inner),
            )


def check_layout(
    file: SourceFile, if_statement: ast.If, branches: list[list[ast.stmt]]
) -> None:
    """Raises `LayoutError` unless each branch is on lines of its own, indented more than the `if`."""
    outer = _checked_indentation(file, if_statement)
    for branch in branches:
        inner = _checked_indentation(file, branch[0])
        if not inner.startswith(outer) or inner == outer:
            raise LayoutError(
                "The indentation of a branch does not extend the indentation of the if statement."
            )
        if not statement_fills_its_lines(file, branch[-1]):
            raise LayoutError(
                "The last statement of a branch shares a line with another statement."
            )
        if _checked_indentation(file, branch[-1]) != inner:
            raise LayoutError("A branch mixes tabs and spaces in different ways.")


def _checked_indentation(file: SourceFile, statement: ast.stmt) -> str:
    indentation = indentation_of(file, statement)
    if indentation.strip(" \t"):
        raise LayoutError(
            "A statement does not start its line, or has a form feed in its indentation."
        )
    line = file.position_of_offset(statement_start(file, statement)).line
    if continues_the_line_before(file, file.line_start_offset(line)):
        raise LayoutError("The line before a statement ends with a backslash.")
    return indentation


def name_bindings(
    bindings: WorkspaceBindings,
    file: SourceFile,
    statement: ast.stmt,
    offset_after_edits: Callable[[int], int | None] = lambda offset: offset,
) -> list[NameBinding]:
    """The role and symbol of every name in the statement, in order.

    Scopes that start inside the statement (a lambda, comprehension, or def in it) are numbered in order instead of
    by offset, so two copies of a statement at different places compare equal when their names bind alike.
    `offset_after_edits` maps the start of any other scope of the file, such as that of a function defined below whose
    parameter the statement passes by keyword, to where the edits move it.
    """
    start = statement_start(file, statement)
    end = file.end_offset(statement)
    occurrences = sorted(
        (
            o
            for o in bindings.occurrences_in_file(file.path)
            if start <= o.start_offset < end
        ),
        key=lambda o: (o.start_offset, o.end_offset, o.role.value),
    )
    inner_scope_starts = sorted(
        {
            key.start_offset
            for o in occurrences
            for symbol in (o.symbol, *o.alternatives)
            for key in symbol.scope
            if start <= key.start_offset < end
        }
    )
    ordinal = {offset: -1 - index for index, offset in enumerate(inner_scope_starts)}

    def normalized(symbol: Symbol) -> Symbol:
        if symbol.module != file.module_key:
            return symbol
        scope = tuple(
            ScopeKey(
                key.kind,
                ordinal[key.start_offset]
                if key.start_offset in ordinal
                else offset_after_edits(key.start_offset),
            )
            for key in symbol.scope
        )
        return Symbol(symbol.kind, symbol.module, scope, symbol.name)

    return [
        (
            o.role,
            o.source_name,
            normalized(o.symbol),
            tuple(normalized(a) for a in o.alternatives),
        )
        for o in occurrences
    ]


def offsets_after(
    workspace: Workspace, edits: tuple[TextEdit, ...], file: SourceFile
) -> Callable[[int], int | None]:
    return OffsetShifter(workspace.edit_spans(edits)[file.path]).shift


def verify_restructured_tree(
    old_file: SourceFile,
    new_file: SourceFile,
    if_statement: ast.If,
    restructure: Callable[[list[ast.stmt], int, list[list[ast.stmt]]], None],
    elif_count: int,
) -> tuple[ast.If, list[ast.stmt]]:
    """Checks that the new tree is the old one restructured as intended; returns the new `if` and its block.

    `restructure` changes, in a copy of the old tree, the block holding the `if`, given the index of the `if` in it and
    the branches of its chain.
    """
    expected = copy.deepcopy(old_file.tree)
    position = (if_statement.lineno, if_statement.col_offset)
    expected_if = _if_at(expected, position)
    expected_block = block_containing(
        parent_map(expected)[id(expected_if)], expected_if
    )
    restructure(
        expected_block,
        expected_block.index(expected_if),
        _branches_of_copy(expected_if, elif_count),
    )
    if syntax_trees.dump(expected) != syntax_trees.dump(new_file.tree):
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "The restructured statements are not as intended.",
        )
    new_if = _if_at(new_file.tree, position)
    return new_if, block_containing(parent_map(new_file.tree)[id(new_if)], new_if)


def _if_at(tree: ast.AST, position: tuple[int, int]) -> ast.If:
    return next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.If) and (node.lineno, node.col_offset) == position
    )


def _branches_of_copy(if_statement: ast.If, elif_count: int) -> list[list[ast.stmt]]:
    links = [if_statement]
    for _ in range(elif_count):
        links.append(links[-1].orelse[0])
    return branches_of(links)


def branches_of_new_if(new_if: ast.If, elif_count: int) -> list[list[ast.stmt]]:
    return _branches_of_copy(new_if, elif_count)
