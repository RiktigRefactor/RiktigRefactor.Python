"""What Consolidate duplicate conditional fragments and Move statement into branches share: the branches of an
`if`/`elif`/`else` chain, which statements may move between a branch and the code after the `if`, and the symbols
that the names of a statement bind to.
"""

import ast
import copy
from collections.abc import Callable

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.protocol import RefusalCodes, RefusalError
from riktigrefactor.semantics import OccurrenceRole, ScopeKey, Symbol, WorkspaceBindings
from riktigrefactor.source_statements import parent_map, statement_start
from riktigrefactor.workspace import SourceFile

IF_HAS_NO_ELSE = "if-has-no-else"
STATEMENT_NOT_MOVABLE = "statement-not-movable"
LAYOUT_NOT_SUPPORTED = "if-layout-not-supported"

JUMPS = (ast.Return, ast.Raise, ast.Break, ast.Continue)
_NESTED_SCOPE_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)

NameBinding = tuple[OccurrenceRole, str, Symbol, tuple[Symbol, ...]]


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
            if start <= offset <= start + len("if") and file.text.startswith("if", start):
                return node
    return None


def block_containing(parent: ast.AST, statement: ast.stmt) -> list[ast.stmt]:
    for _, value in ast.iter_fields(parent):
        if isinstance(value, list) and any(item is statement for item in value):
            return value
    raise ValueError("the statement is not in a block of its parent")


def _statements_in_the_same_scope(statements: list[ast.stmt]) -> list[ast.stmt]:
    found = []
    for statement in statements:
        found.append(statement)
        if isinstance(statement, _NESTED_SCOPE_NODES):
            continue
        for node in ast.iter_child_nodes(statement):
            if isinstance(node, ast.stmt):
                found.extend(_statements_in_the_same_scope([node]))
            elif isinstance(node, (ast.ExceptHandler, ast.match_case)):
                found.extend(_statements_in_the_same_scope(node.body))
    return found


def _is_in_function(context: AnalyzedWorkspace, file: SourceFile, node: ast.AST) -> bool:
    parent = context.parents.of(file, node)
    while parent is not None:
        if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return True
        if isinstance(parent, ast.ClassDef):
            return False
        parent = context.parents.of(file, parent)
    return False


def check_statement_can_move(context: AnalyzedWorkspace, file: SourceFile, statement: ast.stmt) -> None:
    """Refuses declarations whose meaning depends on where they are written."""
    is_in_function = _is_in_function(context, file, statement)
    for inner in _statements_in_the_same_scope([statement]):
        if isinstance(inner, (ast.Global, ast.Nonlocal)):
            raise RefusalError(
                STATEMENT_NOT_MOVABLE,
                "The statement has a global or nonlocal declaration, which applies to the whole scope and must come "
                "before every use of the name.",
                file.location_of_node(inner),
            )
        if isinstance(inner, ast.AnnAssign) and not is_in_function:
            raise RefusalError(
                STATEMENT_NOT_MOVABLE,
                "The statement is an annotated assignment outside a function, whose annotation is recorded "
                "differently when it is inside an if statement.",
                file.location_of_node(inner),
            )


def check_reindented_copy_means_the_same(file: SourceFile, statement: ast.stmt, reindented_text: str) -> None:
    """Refuses when changing the indentation changes the statement, as it does the recorded text of an expression
    that continues onto another line inside a template string."""
    if reindented_text[:1].isspace():
        copied = ast.parse("if True:\n" + reindented_text).body[0].body[0]
    else:
        copied = ast.parse(reindented_text).body[0]
    if ast.dump(copied) != ast.dump(statement):
        raise RefusalError(
            LAYOUT_NOT_SUPPORTED,
            "Changing the indentation of the statement would change it, such as the text of an expression inside "
            "a string.",
            file.location_of_node(statement),
        )


def name_bindings(bindings: WorkspaceBindings, file: SourceFile, statement: ast.stmt) -> list[NameBinding]:
    """The role and symbol of every name in the statement, in order.

    Scopes that start inside the statement (a lambda, comprehension, or def in it) are numbered in order instead of
    by offset, so two copies of a statement at different places compare equal when their names bind alike.
    """
    start = statement_start(file, statement)
    end = file.end_offset(statement)
    occurrences = sorted(
        (o for o in bindings.occurrences_in_file(file.path) if start <= o.start_offset < end),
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
        scope = tuple(ScopeKey(key.kind, ordinal.get(key.start_offset, key.start_offset)) for key in symbol.scope)
        return Symbol(symbol.kind, symbol.module, scope, symbol.name)

    return [
        (o.role, o.source_name, normalized(o.symbol), tuple(normalized(a) for a in o.alternatives))
        for o in occurrences
    ]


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
    expected_block = block_containing(parent_map(expected)[id(expected_if)], expected_if)
    restructure(expected_block, expected_block.index(expected_if), _branches_of_copy(expected_if, elif_count))
    if ast.dump(expected) != ast.dump(new_file.tree):
        raise RefusalError(RefusalCodes.INTERNAL_VERIFICATION_FAILED, "The restructured statements are not as intended.")
    new_if = _if_at(new_file.tree, position)
    return new_if, block_containing(parent_map(new_file.tree)[id(new_if)], new_if)


def _if_at(tree: ast.AST, position: tuple[int, int]) -> ast.If:
    return next(
        node for node in ast.walk(tree) if isinstance(node, ast.If) and (node.lineno, node.col_offset) == position
    )


def _branches_of_copy(if_statement: ast.If, elif_count: int) -> list[list[ast.stmt]]:
    links = [if_statement]
    for _ in range(elif_count):
        links.append(links[-1].orelse[0])
    return branches_of(links)


def branches_of_new_if(new_if: ast.If, elif_count: int) -> list[list[ast.stmt]]:
    return _branches_of_copy(new_if, elif_count)
