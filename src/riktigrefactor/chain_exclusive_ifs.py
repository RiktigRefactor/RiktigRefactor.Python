"""Chain Exclusive Ifs: `if v == 1: ...` followed by `if v == 2: ...` becomes `if v == 1: ... elif v == 2: ...`.

See docs/chain-exclusive-ifs.md.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

from riktigrefactor.dynamic_access import AnalyzedWorkspace, find_dynamic_access
from riktigrefactor.if_chains import is_elif
from riktigrefactor.protocol import (
    ALLOW_CUSTOM_EQUALITY_OPTION,
    ChainExclusiveIfsRequest,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    allow_custom_equality_from_options,
    returning_refusals,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class ChainExclusiveIfsCodes:
    """The refusal codes of Chain Exclusive Ifs (see refusal-codes.md)."""

    NOT_AN_IF_STATEMENT = "not-an-if-statement"
    NEXT_STATEMENT_NOT_IF = "next-statement-not-if"
    IF_HAS_ELSE = "if-has-else"
    CONDITION_NOT_SUPPORTED = "condition-not-supported"
    VARIABLE_NOT_LOCAL = "variable-not-local"
    CONDITIONS_NOT_EXCLUSIVE = "conditions-not-exclusive"
    VARIABLE_MAY_CHANGE = "variable-may-change"
    EQUALITY_NOT_PROVEN = "equality-not-proven"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"


CUSTOM_EQUALITY_WARNING = "custom-equality-assumed"

_LITERAL_TYPES = (int, bool, str, type(None))
"""Types whose `==` with each other has no effect, cannot raise, and is an equivalence relation."""


_BINDING_ROLES_ALLOWED_OUTSIDE_THE_FIRST_STATEMENT = (
    OccurrenceRole.WRITE,
    OccurrenceRole.AUGMENTED_WRITE,
    OccurrenceRole.ANNOTATION_ONLY,
    OccurrenceRole.DEFINITION,
    OccurrenceRole.PARAMETER,
    OccurrenceRole.IMPORT_BINDING,
    OccurrenceRole.EXCEPT_NAME,
    OccurrenceRole.MATCH_CAPTURE,
)


@dataclass(frozen=True)
class _Condition:
    """`name == literal` or `literal == name`."""

    test: ast.Compare
    name: ast.Name
    literal: ast.expr
    value: object


@returning_refusals
def chain_exclusive_ifs(
    request: ChainExclusiveIfsRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    first = _if_statement_at(context, file, file.offset_of_position(request.position))
    second = _next_statement_if(context, file, first)
    first_conditions = [_condition(file, test) for test in _tests_of_chain(file, first)]
    second_conditions = [
        _condition(file, test) for test in _tests_of_chain(file, second)
    ]
    symbol = _the_one_local_variable(
        context, file, first_conditions + second_conditions
    )
    _check_exclusive(file, first_conditions, second_conditions)
    occurrences = [
        occurrence
        for occurrence in context.bindings.occurrences
        if occurrence.symbol == symbol or symbol in occurrence.alternatives
    ]
    _check_first_statement_keeps_the_variable(context, file, first, symbol, occurrences)
    warnings = _check_equality_is_builtin(
        context, file, symbol, occurrences, first_conditions[0], request
    )
    start = file.start_offset(second)
    edits = (workspace.edit(file.path, start, start + len("if"), "elif"),)
    new_workspace = verify_edits(workspace, edits)
    _verify_chain(
        new_workspace.file(file.path),
        file.start_offset(first),
        len(first_conditions) + len(second_conditions),
    )
    return Success(workspace.root_text, edits, tuple(warnings))


def _if_statement_at(
    context: AnalyzedWorkspace, file: SourceFile, offset: int
) -> ast.If:
    """The innermost `if` statement or `elif` clause whose header (up to its body) holds the offset."""
    found = None
    for node in ast.walk(file.tree):
        if isinstance(node, ast.If) and file.start_offset(
            node
        ) <= offset < file.start_offset(node.body[0]):
            if found is None or file.start_offset(node) > file.start_offset(found):
                found = node
    if found is None:
        raise RefusalError(
            ChainExclusiveIfsCodes.NOT_AN_IF_STATEMENT,
            "The cursor is not on the header of an if statement.",
        )
    if is_elif(file, found, context.parents.of(file, found)):
        raise RefusalError(
            ChainExclusiveIfsCodes.NOT_AN_IF_STATEMENT,
            "The cursor is on an elif clause; put it on the if that starts the statement.",
            file.location_of_node(found.test),
        )
    return found


def _next_statement_if(
    context: AnalyzedWorkspace, file: SourceFile, statement: ast.If
) -> ast.If:
    parent = context.parents.of(file, statement)
    block = next(
        value
        for _, value in ast.iter_fields(parent)
        if isinstance(value, list) and statement in value
    )
    following = block[block.index(statement) + 1 :][:1]
    if not following or not isinstance(following[0], ast.If):
        raise RefusalError(
            ChainExclusiveIfsCodes.NEXT_STATEMENT_NOT_IF,
            "The statement after this if statement, in the same block, is not an if statement.",
            file.location_of_node(statement.test),
        )
    return following[0]


def _tests_of_chain(file: SourceFile, statement: ast.If) -> list[ast.expr]:
    """The conditions of the `if` and its `elif` clauses; refuses an `else`."""
    tests = []
    while True:
        tests.append(statement.test)
        if not statement.orelse:
            return tests
        nested = statement.orelse[0]
        if isinstance(nested, ast.If) and is_elif(file, nested, statement):
            statement = nested
            continue
        raise RefusalError(
            ChainExclusiveIfsCodes.IF_HAS_ELSE,
            "The if statement has an else clause. In the original, an else of the second statement runs after a branch "
            "of the first one; in the chain, it would not.",
            file.location_of_node(statement.orelse[0]),
        )


def _literal_value(node: ast.expr) -> tuple[bool, object]:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        operand = node.operand
        if isinstance(operand, ast.Constant) and type(operand.value) is int:
            if isinstance(node.op, ast.USub):
                return True, -operand.value
            return True, operand.value
        return False, None
    if isinstance(node, ast.Constant) and type(node.value) in _LITERAL_TYPES:
        return True, node.value
    return False, None


def _condition(file: SourceFile, test: ast.expr) -> _Condition:
    if (
        isinstance(test, ast.Compare)
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq)
    ):
        left, right = test.left, test.comparators[0]
        for name, literal in ((left, right), (right, left)):
            is_literal, value = _literal_value(literal)
            if isinstance(name, ast.Name) and is_literal:
                return _Condition(test, name, literal, value)
    raise RefusalError(
        ChainExclusiveIfsCodes.CONDITION_NOT_SUPPORTED,
        "The condition is not `name == literal` or `literal == name`, with an int, bool, str, or None literal. "
        "To chain conditions on an attribute or another expression, first make every condition compare the same "
        "local variable (Extract Variable replaces only the occurrence it is given).",
        file.location_of_node(test),
    )


def _the_one_local_variable(
    context: AnalyzedWorkspace, file: SourceFile, conditions: list[_Condition]
) -> Symbol:
    """The function's local or parameter that every condition reads, in its own function."""
    module = context.bindings.module_of_file(file.path)
    symbol = None
    for condition in conditions:
        occurrences = module.occurrences_of_node(condition.name)
        location = file.location_of_node(condition.name)
        if len(occurrences) != 1 or occurrences[0].alternatives:
            raise RefusalError(
                ChainExclusiveIfsCodes.VARIABLE_NOT_LOCAL,
                "The name might be looked up in a class body.",
                location,
            )
        occurrence = occurrences[0]
        candidate = occurrence.symbol
        is_local = (
            candidate.kind is SymbolKind.BINDING
            and candidate.scope
            and candidate.scope[-1].kind is ScopeKind.FUNCTION
            and occurrence.scope.path == candidate.scope
        )
        if not is_local:
            raise RefusalError(
                ChainExclusiveIfsCodes.VARIABLE_NOT_LOCAL,
                "The name is not a local variable or parameter of the function that contains the if statements; "
                "a call in a body could change a global, a class attribute, or a variable of an enclosing function.",
                location,
            )
        if symbol is None:
            symbol = candidate
        elif candidate != symbol:
            raise RefusalError(
                ChainExclusiveIfsCodes.CONDITION_NOT_SUPPORTED,
                "The conditions compare different variables.",
                location,
            )
    assert symbol is not None
    for _, description, location in find_dynamic_access(context, [symbol]):
        raise RefusalError(
            ChainExclusiveIfsCodes.DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may read or assign the variable by its spelling.",
            location,
        )
    return symbol


def _check_exclusive(
    file: SourceFile, first: list[_Condition], second: list[_Condition]
) -> None:
    """A value equal to a literal of each statement would make the two literals equal, since `==` is an equivalence."""
    for earlier in first:
        for later in second:
            if earlier.value == later.value:
                raise RefusalError(
                    ChainExclusiveIfsCodes.CONDITIONS_NOT_EXCLUSIVE,
                    f"The literals {_text(file, earlier.literal)} and {_text(file, later.literal)} are equal in "
                    "Python, so both conditions can be true and the original runs both branches.",
                    file.location_of_node(later.literal),
                )


def _text(file: SourceFile, node: ast.AST) -> str:
    return file.text[file.start_offset(node) : file.end_offset(node)]


def _check_first_statement_keeps_the_variable(
    context: AnalyzedWorkspace,
    file: SourceFile,
    first: ast.If,
    symbol: Symbol,
    occurrences: list[Occurrence],
) -> None:
    """After a branch of the first statement ran, the variable must still equal that branch's literal."""
    start, end = file.start_offset(first), file.end_offset(first)
    for occurrence in occurrences:
        if occurrence.role is OccurrenceRole.READ:
            continue
        location = context.file(occurrence.file).location_of_offsets(
            occurrence.start_offset, occurrence.end_offset
        )
        if occurrence.scope.path != symbol.scope:
            raise RefusalError(
                ChainExclusiveIfsCodes.VARIABLE_MAY_CHANGE,
                "A nested function or class binds or declares the variable, so a call in a body could change it.",
                location,
            )
        if occurrence.file == file.path and start <= occurrence.start_offset < end:
            raise RefusalError(
                ChainExclusiveIfsCodes.VARIABLE_MAY_CHANGE,
                "A body of the first if statement binds or deletes the variable, so the second statement's condition "
                "could be true after it.",
                location,
            )
        if occurrence.role not in _BINDING_ROLES_ALLOWED_OUTSIDE_THE_FIRST_STATEMENT:
            raise RefusalError(
                ChainExclusiveIfsCodes.VARIABLE_MAY_CHANGE,
                "The function deletes the variable, or uses it in a way that is not known to be safe.",
                location,
            )
        if _is_in_generator_expression(context, occurrence):
            raise RefusalError(
                ChainExclusiveIfsCodes.VARIABLE_MAY_CHANGE,
                "A generator expression assigns the variable, and a body could run it.",
                location,
            )


def _is_in_generator_expression(
    context: AnalyzedWorkspace, occurrence: Occurrence
) -> bool:
    """Whether a `:=` binds the function's variable each time that a generator expression goes on."""
    file = context.file(occurrence.file)
    node = occurrence.node
    while node is not None and not isinstance(node, ast.stmt):
        if isinstance(node, ast.GeneratorExp):
            return True
        node = context.parents.of(file, node)
    return False


def _check_equality_is_builtin(
    context: AnalyzedWorkspace,
    file: SourceFile,
    symbol: Symbol,
    occurrences: list[Occurrence],
    first_condition: _Condition,
    request: ChainExclusiveIfsRequest,
) -> list[RefactoringWarning]:
    """The variable's value is always a literal of `_LITERAL_TYPES` when every binding of it is `name = literal`."""
    for occurrence in occurrences:
        if occurrence.role is OccurrenceRole.READ:
            continue
        occurrence_file = context.file(occurrence.file)
        parent = context.parents.of(occurrence_file, occurrence.node)
        is_literal_assignment = (
            occurrence.role is OccurrenceRole.WRITE
            and isinstance(parent, ast.Assign)
            and parent.targets == [occurrence.node]
            and _literal_value(parent.value)[0]
        )
        if is_literal_assignment:
            continue
        location = occurrence_file.location_of_offsets(
            occurrence.start_offset, occurrence.end_offset
        )
        message = (
            "The variable is bound other than by `name = literal` (an int, bool, str, or None), so it might hold an "
            "object whose __eq__ has effects, raises, or is true for two of the literals."
        )
        if not request.allow_custom_equality:
            raise RefusalError(
                ChainExclusiveIfsCodes.EQUALITY_NOT_PROVEN,
                message,
                location,
                "To chain anyway, which changes behavior if the variable holds such an object, set the option "
                f"{ALLOW_CUSTOM_EQUALITY_OPTION}.",
            )
        return [
            RefactoringWarning(
                CUSTOM_EQUALITY_WARNING,
                f"{symbol.name} is assumed to have the builtin equality of the literals; if it holds an object whose "
                "__eq__ has effects, raises, or is true for two of the literals, the chain behaves differently.",
                file.location_of_node(first_condition.name),
            )
        ]
    return []


def _verify_chain(new_file: SourceFile, first_start: int, clause_count: int) -> None:
    """The first statement is now one `if` / `elif` chain with the clauses of both, and no `else`."""
    statement = next(
        (
            node
            for node in ast.walk(new_file.tree)
            if isinstance(node, ast.If) and new_file.start_offset(node) == first_start
        ),
        None,
    )
    count = 0
    while statement is not None:
        count += 1
        nested = statement.orelse[0] if statement.orelse else None
        if nested is not None and not (
            isinstance(nested, ast.If) and is_elif(new_file, nested, statement)
        ):
            break
        statement = nested
    if count != clause_count:
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "After the edit, the if statement is not one chain of the clauses of both statements.",
        )


DESCRIPTOR = RefactoringDescriptor(
    name="chain-exclusive-ifs",
    help="join an if statement with the next one into an if/elif chain when at most one can be true",
    location_kind=AtCursor(),
    request_class=ChainExclusiveIfsRequest,
    run=chain_exclusive_ifs,
    request_from_options=lambda location, options: ChainExclusiveIfsRequest(
        location.file,
        location.start,
        allow_custom_equality_from_options(options),
        location.selection_pattern,
    ),
    add_command_line_options=lambda command: command.add_argument(
        "--allow-custom-equality",
        action="store_true",
        help="chain even if the variable might hold an object with its own __eq__; this can change behavior",
    ),
    request_from_command_line=lambda location, arguments: ChainExclusiveIfsRequest(
        location.file,
        location.start,
        arguments.allow_custom_equality,
        location.selection_pattern,
    ),
)
