"""Simplify Constant Condition: replaces an `if` or `elif` whose condition literals decide with the branch that runs, or takes
the literals out of a condition that they do not decide.

See docs/simplify-constant-condition.md.
"""

from __future__ import annotations

import ast
import io
import re
import warnings
from dataclasses import dataclass

from riktigrefactor import syntax_trees
from riktigrefactor.dropped_code import (
    check_docstring_stays,
    check_enclosing_code_stays,
    check_no_annotation_is_dropped,
    check_scopes_stay,
)
from riktigrefactor.matching_nodes import MatchingNodes
from riktigrefactor.parentheses import is_the_same_without_parentheses
from riktigrefactor.partly_constant_conditions import (
    ConditionSimplifier,
    PartlyConstantConditionCodes,
    SimplerCondition,
    span_with_parentheses,
)
from riktigrefactor.probe_client import PROBE, is_moved
from riktigrefactor.protocol import (
    RefusalCodes,
    RefusalError,
    Result,
    SimplifyConstantConditionRequest,
    Success,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.source_statements import (
    lines_of_statement,
    newline_of,
    parent_map,
    string_continuation_lines,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class SimplifyConstantConditionCodes:
    """The refusal codes of Simplify Constant Condition (see refusal-codes.md)."""

    NOT_AN_IF_STATEMENT = "not-an-if-statement"
    CONDITION_NOT_CONSTANT = "condition-not-constant"
    CONDITION_RAISES = "condition-raises"
    LAYOUT_NOT_SUPPORTED = "if-layout-not-supported"
    TRUTH_TEST_COUNT_CHANGES = PartlyConstantConditionCodes.TRUTH_TEST_COUNT_CHANGES


_NUMBER_TYPES = (int, float, complex)
"""`bool` is a subclass of `int`, so `True` and `False` count as numbers, as they do for `==`."""
_LITERAL_KINDS: tuple[tuple[type, ...], ...] = (
    _NUMBER_TYPES,
    (str,),
    (bytes,),
    (type(None),),
)
_COMPARISON_OPERATORS = (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)
_ELSE_LINE = re.compile(r"[ \t]*else[ \t]*:")


@dataclass(frozen=True)
class _Replacement:
    """One text edit, and the spans of the original text whose content it drops."""

    start: int
    end: int
    new_text: str
    removed_spans: tuple[tuple[int, int], ...]


@experimental_refactoring
def simplify_constant_condition(
    request: SimplifyConstantConditionRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    parents = parent_map(file.tree)
    statement = _if_statement_at(file, file.offset_of_position(request.position))
    parent = parents[id(statement)]
    is_elif = _is_elif(file, statement, parent)
    simplifier = ConditionSimplifier(
        workspace.target,
        file,
        lambda expression: _constant_truth_value(file, expression),
    )
    condition = simplifier.simplified(statement.test)
    if not isinstance(condition, bool):
        return _with_shorter_condition(
            workspace, file, parents, statement, condition, simplifier.dropped
        )
    condition_is_true = condition
    kept = statement.body if condition_is_true else statement.orelse
    dropped = [
        statement.test,
        *(statement.orelse if condition_is_true else statement.body),
    ]
    expected_tree, expected_parent = _expected_tree(
        file.tree, statement, parent, kept, is_elif
    )
    check_no_annotation_is_dropped(file, parents, statement, dropped)
    check_docstring_stays(file, statement, parent, expected_parent)
    if is_elif:
        replacement = _elif_replacement(file, statement, condition_is_true)
    else:
        replacement = _if_replacement(
            file, statement, condition_is_true, _block_of(parent, statement)
        )
    edits = (
        workspace.edit(
            file.path, replacement.start, replacement.end, replacement.new_text
        ),
    )
    new_text = workspace.apply_edits(edits)[file.path]
    check_scopes_stay(workspace.target, file, new_text, dropped)
    check_enclosing_code_stays(workspace.target, file, parents, statement, new_text)
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    if syntax_trees.dump(new_workspace.file(file.path).tree) != syntax_trees.dump(
        expected_tree
    ):
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "The simplified code is not the original with the if statement replaced by the branch that runs.",
        )
    return Success(workspace.root_text, edits)


def _with_shorter_condition(
    workspace: Workspace,
    file: SourceFile,
    parents: dict[int, ast.AST],
    statement: ast.If,
    condition: SimplerCondition,
    dropped: list[ast.expr],
) -> Result:
    if condition.tree is statement.test:
        raise _not_constant(file, statement.test)
    start, end = span_with_parentheses(file, statement.test)
    text = condition.text
    is_bare_yield = isinstance(condition.tree, (ast.Yield, ast.YieldFrom))
    if is_bare_yield or not is_the_same_without_parentheses(text, condition.tree):
        text = f"({text})"
    if file.text[:start].endswith("if"):
        text = f" {text}"
    edits = (workspace.edit(file.path, start, end, text),)
    new_text = workspace.apply_edits(edits)[file.path]
    check_scopes_stay(workspace.target, file, new_text, dropped)
    check_enclosing_code_stays(workspace.target, file, parents, statement, new_text)
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    copies = MatchingNodes()
    expected = copies.add_copy_of(file.tree)
    copies.of(statement).test = condition.tree
    if syntax_trees.dump(new_workspace.file(file.path).tree) != syntax_trees.dump(
        expected
    ):
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "The new code is not the original with a shorter condition.",
        )
    return Success(workspace.root_text, edits)


def _if_statement_at(file: SourceFile, offset: int) -> ast.If:
    """The innermost `if` statement whose header (from `if` or `elif` to the start of its body) holds the offset."""
    found = None
    for node in ast.walk(file.tree):
        if isinstance(node, ast.If) and file.start_offset(
            node
        ) <= offset < file.start_offset(node.body[0]):
            if found is None or file.start_offset(node) > file.start_offset(found):
                found = node
    if found is None:
        raise RefusalError(
            SimplifyConstantConditionCodes.NOT_AN_IF_STATEMENT,
            "The cursor is not on the header of an if statement or an elif clause.",
        )
    return found


def _is_elif(file: SourceFile, statement: ast.stmt, parent: ast.AST | None) -> bool:
    """Whether the statement is written `elif`, rather than as the only statement of an `else` block."""
    if not (isinstance(parent, ast.If) and parent.orelse == [statement]):
        return False
    return file.text.startswith("elif", file.start_offset(statement))


def _literal_kind(node: ast.expr) -> tuple[type, ...] | None:
    """The kind of a literal operand of a comparison (a number, maybe signed, a string, bytes, or None)."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        if _literal_kind(node.operand) is _NUMBER_TYPES:
            return _NUMBER_TYPES
        return None
    if not isinstance(node, ast.Constant):
        return None
    for kind in _LITERAL_KINDS:
        if isinstance(node.value, kind):
            return kind
    return None


def _first_part_that_is_not_constant(node: ast.expr) -> ast.expr | None:
    """None when the condition is made only of literals, `not`, `and`, `or`, and comparisons of literals of a kind."""
    if isinstance(node, ast.BoolOp):
        for value in node.values:
            found = _first_part_that_is_not_constant(value)
            if found is not None:
                return found
        return None
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return _first_part_that_is_not_constant(node.operand)
    if isinstance(node, ast.Compare):
        operands = [node.left, *node.comparators]
        for operand in operands:
            if _literal_kind(operand) is None:
                return operand
        for operator, left, right in zip(node.ops, operands, operands[1:]):
            if not isinstance(operator, _COMPARISON_OPERATORS) or _literal_kind(
                left
            ) is not _literal_kind(right):
                return node
        return None
    if _literal_kind(node) is None:
        return node
    return None


def _not_constant(file: SourceFile, test: ast.expr) -> RefusalError:
    return RefusalError(
        SimplifyConstantConditionCodes.CONDITION_NOT_CONSTANT,
        "The condition is not made only of literals (numbers, strings, bytes, True, False, None), not, and, or, "
        "and ==, !=, <, <=, >, >= between literals of the same kind; nor does it have such a part as an operand of "
        "and or or that can go away.",
        file.location_of_node(_first_part_that_is_not_constant(test) or test),
    )


def _constant_truth_value(file: SourceFile, test: ast.expr) -> bool | None:
    """The truth of an expression made only of literals; None for any other."""
    if _first_part_that_is_not_constant(test) is not None:
        return None
    if PROBE is not None and is_moved("constants"):
        truth, name, message = PROBE.ask(
            "compiler_of_the_running_python", "truth_of_literals", ast.unparse(test)
        )
        if name:
            raise RefusalError(
                SimplifyConstantConditionCodes.CONDITION_RAISES,
                f"Evaluating the condition raises {name}: {message}",
                file.location_of_node(test),
            )
        return bool(truth)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            value = eval(
                compile(
                    syntax_trees.compilable(ast.Expression(test)), file.path, "eval"
                ),
                {"__builtins__": {}},
            )
            return bool(value)
    except Exception as error:
        raise RefusalError(
            SimplifyConstantConditionCodes.CONDITION_RAISES,
            f"Evaluating the condition raises {type(error).__name__}: {error}",
            file.location_of_node(test),
        ) from None


def _block_of(parent: ast.AST, statement: ast.stmt) -> list[ast.stmt]:
    for _, value in ast.iter_fields(parent):
        if isinstance(value, list) and any(item is statement for item in value):
            return value
    raise RefusalError(
        RefusalCodes.INTERNAL_VERIFICATION_FAILED,
        "The if statement's block was not found.",
    )


def _expected_tree(
    tree: ast.Module,
    statement: ast.If,
    parent: ast.AST,
    kept: list[ast.stmt],
    is_elif: bool,
) -> tuple[ast.Module, ast.AST]:
    """The module with the `if` statement replaced by the statements that run (`pass` if the block would be empty).

    Also returns the node that holds the `if` statement, in the new module.
    """
    copies = MatchingNodes()
    expected = copies.add_copy_of(tree)
    expected_parent = copies.of(parent)
    expected_statement = copies.of(statement)
    expected_kept = (
        expected_statement.body if kept is statement.body else expected_statement.orelse
    )
    if is_elif:
        assert isinstance(expected_parent, ast.If)
        expected_parent.orelse = expected_kept
        return expected, expected_parent
    block = _block_of(expected_parent, expected_statement)
    position = next(i for i, item in enumerate(block) if item is expected_statement)
    replacement = list(expected_kept)
    if (
        len(block) == 1
        and not replacement
        and not isinstance(expected_parent, ast.Module)
    ):
        replacement = [ast.Pass()]
    block[position : position + 1] = replacement
    return expected, expected_parent


def _line_of(file: SourceFile, offset: int) -> int:
    return file.position_of_offset(offset).line


def _layout_refusal(file: SourceFile, statement: ast.If, message: str) -> RefusalError:
    return RefusalError(
        SimplifyConstantConditionCodes.LAYOUT_NOT_SUPPORTED,
        message,
        file.location_of_offsets(
            file.start_offset(statement), file.end_offset(statement.test)
        ),
    )


def _end_of_lines(file: SourceFile, last_line: int) -> int:
    """The offset after the line break of the line, or the end of the file."""
    if last_line < file.line_count:
        return file.line_start_offset(last_line + 1)
    return len(file.text)


def _indentation(file: SourceFile, offset: int) -> str:
    return file.text[file.line_start_offset(_line_of(file, offset)) : offset]


def _header_end_line(file: SourceFile, statement: ast.If) -> int:
    """The line of the colon that ends the header, which must be the last thing on it, apart from a comment."""
    position = file.end_offset(statement.test)
    while file.text[position] != ":":
        if file.text[position] == "#":
            position = file.text.index("\n", position)
        position += 1
    line = _line_of(file, position)
    rest = file.text[position + 1 : file.line_text_end_offset(line)].strip()
    if (
        not (rest == "" or rest.startswith("#"))
        or _line_of(file, file.start_offset(statement.body[0])) == line
    ):
        raise _layout_refusal(file, statement, "The body starts on the header's line.")
    return line


def _else_line(file: SourceFile, statement: ast.If) -> int:
    """The line of `else:`; between the body and it there are only blank and comment lines."""
    first = _line_of(file, file.end_offset(statement.body[-1])) + 1
    else_body_line = _line_of(file, file.start_offset(statement.orelse[0]))
    for line in range(first, else_body_line + 1):
        text = file.text[file.line_start_offset(line) : file.line_text_end_offset(line)]
        if text.strip() == "" or text.lstrip(" \t").startswith("#"):
            continue
        if _ELSE_LINE.match(text) and line != else_body_line:
            return line
        break
    raise _layout_refusal(
        file, statement, "The else block starts on the line of `else:`."
    )


@dataclass(frozen=True)
class _Clauses:
    """Offsets of an `if` statement's parts in whole lines."""

    header_start: int
    body_start: int
    body_end: int
    """Where the next clause (`elif` or `else`) starts, or the end of the statement's lines."""
    else_body_start: int | None
    """After the `else:` line, when the statement has an `else` block."""
    end: int


def _clauses(
    file: SourceFile, statement: ast.If, is_elif_of_statement: bool
) -> _Clauses:
    start_line = _line_of(file, file.start_offset(statement))
    if _indentation(file, file.start_offset(statement)).strip(" \t\f") != "":
        raise _layout_refusal(file, statement, "The statement does not start its line.")
    _, end = lines_of_statement(file, statement)
    body_start = file.line_start_offset(_header_end_line(file, statement) + 1)
    body_end = end
    else_body_start = None
    if statement.orelse and is_elif_of_statement:
        body_end = file.line_start_offset(
            _line_of(file, file.start_offset(statement.orelse[0]))
        )
    elif statement.orelse:
        else_line = _else_line(file, statement)
        body_end = file.line_start_offset(else_line)
        else_body_start = file.line_start_offset(else_line + 1)
    return _Clauses(
        file.line_start_offset(start_line), body_start, body_end, else_body_start, end
    )


def _clauses_of(file: SourceFile, statement: ast.If) -> _Clauses:
    has_elif = bool(statement.orelse) and _is_elif(file, statement.orelse[0], statement)
    return _clauses(file, statement, has_elif)


def _dedented(
    file: SourceFile, start: int, end: int, inner: str, outer: str, statement: ast.If
) -> str:
    """The lines, with indentation `inner` replaced by `outer`; lines that start inside a string are kept."""
    if not (inner.startswith(outer) and len(inner) > len(outer)):
        raise _layout_refusal(
            file, statement, "The block's indentation does not extend the statement's."
        )
    untouchable = string_continuation_lines(file.text)
    lines = []
    for number, line in enumerate(
        io.StringIO(file.text[start:end], newline=""), _line_of(file, start)
    ):
        if number not in untouchable and line.startswith(inner):
            line = outer + line[len(inner) :]
        lines.append(line)
    return "".join(lines)


def _if_replacement(
    file: SourceFile, statement: ast.If, condition_is_true: bool, block: list[ast.stmt]
) -> _Replacement:
    clauses = _clauses_of(file, statement)
    outer = _indentation(file, file.start_offset(statement))
    if condition_is_true:
        inner = _indentation(file, file.start_offset(statement.body[0]))
        text = _dedented(
            file, clauses.body_start, clauses.body_end, inner, outer, statement
        )
        removed: tuple[tuple[int, int], ...] = (
            (clauses.header_start, clauses.body_start),
            (clauses.body_end, clauses.end),
        )
        return _Replacement(
            clauses.header_start,
            clauses.end,
            _ending_like(file, clauses.end, text),
            removed,
        )
    if not statement.orelse:
        text = ""
        if len(block) == 1 and block is not file.tree.body:
            text = _ending_like(
                file, clauses.end, f"{outer}pass{newline_of(file.text)}"
            )
        return _Replacement(
            clauses.header_start,
            clauses.end,
            text,
            ((clauses.header_start, clauses.end),),
        )
    if clauses.else_body_start is None:
        elif_start = file.start_offset(statement.orelse[0])
        return _Replacement(
            clauses.header_start + len(outer),
            elif_start + len("elif"),
            "if",
            ((clauses.header_start, elif_start),),
        )
    inner = _indentation(file, file.start_offset(statement.orelse[0]))
    text = _dedented(
        file, clauses.else_body_start, clauses.end, inner, outer, statement
    )
    removed = ((clauses.header_start, clauses.else_body_start),)
    return _Replacement(
        clauses.header_start,
        clauses.end,
        _ending_like(file, clauses.end, text),
        removed,
    )


def _elif_replacement(
    file: SourceFile, statement: ast.If, condition_is_true: bool
) -> _Replacement:
    clauses = _clauses_of(file, statement)
    if condition_is_true:
        indentation = _indentation(file, file.start_offset(statement))
        else_line = f"{indentation}else:{newline_of(file.text)}"
        text = else_line + file.text[clauses.body_start : clauses.body_end]
        removed = (
            (clauses.header_start, clauses.body_start),
            (clauses.body_end, clauses.end),
        )
        return _Replacement(
            clauses.header_start,
            clauses.end,
            _ending_like(file, clauses.end, text),
            removed,
        )
    return _Replacement(
        clauses.header_start,
        clauses.body_end,
        "",
        ((clauses.header_start, clauses.body_end),),
    )


def _ending_like(file: SourceFile, end: int, text: str) -> str:
    """Without a final line break when the replaced text had none (the statement ends the file)."""
    if file.text[:end].endswith(("\n", "\r")):
        return text
    return text.rstrip("\r\n")


DESCRIPTOR = RefactoringDescriptor(
    name="simplify-constant-condition",
    help="replace an if or elif whose condition literals decide with the branch that runs, or take True and False out of it",
    location_kind=AtCursor(),
    request_class=SimplifyConstantConditionRequest,
    run=simplify_constant_condition,
)
