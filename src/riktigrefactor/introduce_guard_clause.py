"""Introduce Guard Clause: un-nests an `if` by leaving early, with `return`, `continue`, or the jump a branch already ends with or that follows it.

See docs/introduce-guard-clause.md.
"""

from __future__ import annotations

import ast
import copy
import io
import re
import tokenize

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.protocol import (
    IntroduceGuardClauseRequest,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.source_statements import (
    newline_of,
    parent_map,
    statement_fills_its_lines,
    string_continuation_lines,
)
from riktigrefactor.truth_tests import negating_would_change_truth_tests
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class IntroduceGuardClauseCodes:
    """The refusal codes of Introduce Guard Clause (see refusal-codes.md)."""

    NOT_AN_IF_STATEMENT = "not-an-if-statement"
    NOTHING_TO_LEAVE_EARLY = "no-early-exit-possible"
    LAYOUT_NOT_SUPPORTED = "if-layout-not-supported"
    TRUTH_TEST_COUNT_CHANGES = "truth-test-count-changes"


_JUMPS = (ast.Return, ast.Raise, ast.Continue, ast.Break)
_EXPRESSIONS_NOT_NEEDING_PARENTHESES_AFTER_NOT = (
    ast.Name,
    ast.Attribute,
    ast.Call,
    ast.Subscript,
    ast.Compare,
    ast.Constant,
)


@experimental_refactoring
def introduce_guard_clause(
    request: IntroduceGuardClauseRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    statement = _if_statement_at(file, file.offset_of_position(request.position))
    rewrite = _IfRewrite(file, statement)
    parents = parent_map(file.tree)
    if statement.orelse and isinstance(statement.body[-1], _JUMPS):
        new_text, replacements = rewrite.without_else()
    elif (
        statement.orelse
        and isinstance(statement.orelse[-1], _JUMPS)
        and not rewrite.else_is_elif()
    ):
        new_text, replacements = rewrite.with_branches_swapped()
    elif not statement.orelse:
        new_text, replacements = _guarded_without_else(rewrite, parents)
    else:
        raise RefusalError(
            IntroduceGuardClauseCodes.NOTHING_TO_LEAVE_EARLY,
            "Neither branch ends with return, raise, break, or continue.",
            file.location_of_node(statement),
        )
    start = file.line_start_offset(rewrite.first_line)
    end = rewrite.start_of_line(statement.end_lineno + 1)
    if not file.text[start:end].endswith(("\n", "\r")) and new_text.endswith(
        rewrite.newline
    ):
        new_text = new_text[: -len(rewrite.newline)]
    edit = workspace.edit(file.path, start, end, new_text)
    new_workspace = verify_edits(workspace, (edit,), edited_regions_are_rewritten=True)
    _verify_syntax_tree(file, new_workspace.file(file.path), statement, replacements)
    return Success(workspace.root_text, (edit,))


def _if_statement_at(file: SourceFile, offset: int) -> ast.If:
    for node in ast.walk(file.tree):
        if isinstance(node, ast.If):
            start = file.start_offset(node)
            if start <= offset <= start + len("if") and file.text.startswith(
                "if", start
            ):
                return node
    raise RefusalError(
        IntroduceGuardClauseCodes.NOT_AN_IF_STATEMENT,
        "The cursor is not on the `if` of an if statement (not an elif).",
    )


def _guarded_without_else(
    rewrite: _IfRewrite, parents: dict[int, ast.AST]
) -> tuple[str, list[ast.stmt]]:
    statement = rewrite.statement
    parent = parents[id(statement)]
    jump_at_end_of_block = _jump_that_ends(parents, statement)
    if jump_at_end_of_block is not None:
        word = "return" if isinstance(jump_at_end_of_block, ast.Return) else "continue"
        return rewrite.guarded_by(word, jump_at_end_of_block)
    following = _statement_after(parent, statement)
    if isinstance(following, _JUMPS) and not isinstance(statement.body[-1], _JUMPS):
        return rewrite.guarded_by(rewrite.copy_of_following(following), following)
    raise RefusalError(
        IntroduceGuardClauseCodes.NOTHING_TO_LEAVE_EARLY,
        "An `if` without `else` must be the last thing a function body or loop body does, "
        "or be followed by a return, raise, break, or continue that its body does not already end before.",
        rewrite.file.location_of_node(statement),
    )


def _jump_that_ends(parents: dict[int, ast.AST], statement: ast.If) -> ast.stmt | None:
    """The statement that does what reaching the end of the `if` does, if reaching it ends a function or iteration.

    Reaching the end of a `with` body and leaving it by `return` or `continue` both call `__exit__` with no exception.
    """
    last_in_block: ast.stmt = statement
    parent = parents[id(statement)]
    while (
        isinstance(parent, (ast.With, ast.AsyncWith))
        and parent.body[-1] is last_in_block
    ):
        last_in_block = parent
        parent = parents[id(parent)]
    if (
        isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef))
        and parent.body[-1] is last_in_block
    ):
        return ast.Return(value=None)
    if (
        isinstance(parent, (ast.For, ast.AsyncFor, ast.While))
        and parent.body[-1] is last_in_block
    ):
        return ast.Continue()
    return None


def _statement_after(parent: ast.AST, statement: ast.stmt) -> ast.stmt | None:
    """The next statement of the same block."""
    for _, value in ast.iter_fields(parent):
        if isinstance(value, list) and statement in value:
            return next(iter(value[value.index(statement) + 1 :]), None)
    return None


class _IfRewrite:
    def __init__(self, file: SourceFile, statement: ast.If) -> None:
        self.file = file
        self.statement = statement
        self.newline = newline_of(file.text)
        self.first_line = statement.lineno
        if not statement_fills_its_lines(file, statement):
            raise self._refuse("The if statement shares a line with something else.")
        self.indentation = self._indentation_before(statement)
        colon_line, colon_column = self._header_colon()
        self.header_last_line = colon_line
        self.header_comment = self._comment_after_header_colon(colon_line, colon_column)
        self.comment_inside_condition = any(
            (statement.lineno, 0) <= token.start < (colon_line, colon_column)
            for token in self._tokens_of(tokenize.COMMENT)
        )
        self.body_indentation = self._indentation_before(statement.body[0])

    def _refuse(self, message: str) -> RefusalError:
        return RefusalError(
            IntroduceGuardClauseCodes.LAYOUT_NOT_SUPPORTED,
            message,
            self.file.location_of_node(self.statement),
        )

    def start_of_line(self, line: int) -> int:
        if line > self.file.line_count:
            return len(self.file.text)
        return self.file.line_start_offset(line)

    def _lines(self, first_line: int, end_line: int) -> str:
        """The whole lines from `first_line` up to, not including, `end_line`."""
        text = self.file.text[
            self.start_of_line(first_line) : self.start_of_line(end_line)
        ]
        if text and not text.endswith(("\n", "\r")):
            text += self.newline
        return text

    def _indentation_before(self, statement: ast.stmt) -> str:
        text = self.file.text[
            self.file.line_start_offset(statement.lineno) : self.file.start_offset(
                statement
            )
        ]
        if text.strip():
            raise self._refuse("A block starts on the line of its header.")
        return text

    def _tokens_of(self, token_type: int) -> list[tokenize.TokenInfo]:
        readline = io.StringIO(self.file.text, newline="").readline
        return [
            token
            for token in tokenize.generate_tokens(readline)
            if token.exact_type == token_type
        ]

    def _header_colon(self) -> tuple[int, int]:
        """The line and column, as `tokenize` counts them, of the colon that ends the `if` header."""
        test_end = self.file.position_of_offset(
            self.file.end_offset(self.statement.test)
        )
        test_end_column = self.file.end_offset(
            self.statement.test
        ) - self.file.line_start_offset(test_end.line)
        return next(
            token.start
            for token in self._tokens_of(tokenize.COLON)
            if token.start >= (test_end.line, test_end_column)
        )

    def _comment_after_header_colon(self, colon_line: int, colon_column: int) -> str:
        """The comment ending the header line, with the space before it, or an empty string."""
        after_colon = self._lines(colon_line, colon_line + 1)[
            colon_column + 1 :
        ].rstrip()
        if after_colon and not after_colon.lstrip().startswith("#"):
            raise self._refuse("The if header has code after its colon.")
        return after_colon

    def _else_line_and_comment(self) -> tuple[int, str]:
        first = self.statement.orelse[0]
        for line in range(first.lineno - 1, self.statement.body[-1].end_lineno, -1):
            text = self._lines(line, line + 1).strip()
            if text.startswith("else"):
                match = re.fullmatch(r"else\s*:\s*(#.*)?", text)
                if match is None:
                    raise self._refuse("The else line has code on it.")
                return line, match.group(1) or ""
        raise self._refuse("The else is not alone on its line.")

    def _comment_line(self, indentation: str, comment: str) -> str:
        if not comment:
            return ""
        return indentation + comment + self.newline

    def else_is_elif(self) -> bool:
        first = self.statement.orelse[0]
        return len(self.statement.orelse) == 1 and self.file.text.startswith(
            "elif", self.file.start_offset(first)
        )

    def _dedented(self, first_line: int, end_line: int, inner_indentation: str) -> str:
        untouchable = string_continuation_lines(self.file.text)
        lines = []
        text = self._lines(first_line, end_line)
        for number, line in enumerate(io.StringIO(text, newline=""), first_line):
            if number not in untouchable:
                if line.startswith(inner_indentation):
                    line = self.indentation + line[len(inner_indentation) :]
                elif line.lstrip(" \t").startswith("#"):
                    line = self.indentation + line.lstrip(" \t")
            lines.append(line)
        return "".join(lines)

    def _header_with_negated_test(self) -> str:
        if self.comment_inside_condition:
            raise self._refuse(
                "The condition has a comment, which negating it could lose."
            )
        test = self.statement.test
        is_negated_already = isinstance(test, ast.UnaryOp) and isinstance(
            test.op, ast.Not
        )
        negated = test.operand if is_negated_already else test
        if negating_would_change_truth_tests(negated):
            raise RefusalError(
                IntroduceGuardClauseCodes.TRUTH_TEST_COUNT_CHANGES,
                "Python before 3.7 may test an operand of the negated condition for truth a different number of times.",
                self.file.location_of_node(test),
            )
        if is_negated_already:
            condition = self._source_of(test.operand)
            if "\n" in condition or isinstance(test.operand, newer_syntax.NamedExpr):
                condition = f"({condition})"
        else:
            condition = self._source_of(test)
            if "\n" in condition or not isinstance(
                test, _EXPRESSIONS_NOT_NEEDING_PARENTHESES_AFTER_NOT
            ):
                condition = f"({condition})"
            condition = f"not {condition}"
        return f"{self.indentation}if {condition}:{self.header_comment}{self.newline}"

    def _source_of(self, node: ast.expr | ast.stmt) -> str:
        return self.file.text[self.file.start_offset(node) : self.file.end_offset(node)]

    def _negated_test(self) -> ast.expr:
        test = self.statement.test
        if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
            return test.operand
        return ast.UnaryOp(op=ast.Not(), operand=test)

    def copy_of_following(self, following: ast.stmt) -> str:
        """The source of the statement after the `if`, indented to go in the guard, without its trailing comment."""
        if not statement_fills_its_lines(self.file, following):
            raise self._refuse(
                "The statement after the if shares a line with something else."
            )
        untouchable = string_continuation_lines(self.file.text)
        lines = []
        for number, line in enumerate(
            io.StringIO(self._source_of(following), newline=""), following.lineno
        ):
            if (
                number != following.lineno
                and number not in untouchable
                and line.startswith(self.indentation)
            ):
                line = self.body_indentation + line[len(self.indentation) :]
            lines.append(line)
        return "".join(lines)

    def guarded_by(
        self, jump_source: str, jump: ast.stmt
    ) -> tuple[str, list[ast.stmt]]:
        body = self._dedented(
            self.header_last_line + 1,
            self.statement.end_lineno + 1,
            self.body_indentation,
        )
        text = (
            self._header_with_negated_test()
            + self.body_indentation
            + jump_source
            + self.newline
            + body
        )
        guard = ast.If(test=self._negated_test(), body=[jump], orelse=[])
        return text, [guard, *self.statement.body]

    def without_else(self) -> tuple[str, list[ast.stmt]]:
        if self.else_is_elif():
            elif_start = self.file.start_offset(self.statement.orelse[0])
            elif_line = self.file.position_of_offset(elif_start).line
            after = self._lines(elif_line, self.statement.end_lineno + 1)
            text = self._lines(self.first_line, elif_line) + after.replace(
                "elif", "if", 1
            )
        else:
            else_line, else_comment = self._else_line_and_comment()
            else_indentation = self._indentation_before(self.statement.orelse[0])
            text = (
                self._lines(self.first_line, else_line)
                + self._comment_line(self.indentation, else_comment)
                + self._dedented(
                    else_line + 1, self.statement.end_lineno + 1, else_indentation
                )
            )
        guard = ast.If(test=self.statement.test, body=self.statement.body, orelse=[])
        return text, [guard, *self.statement.orelse]

    def with_branches_swapped(self) -> tuple[str, list[ast.stmt]]:
        else_line, else_comment = self._else_line_and_comment()
        else_indentation = self._indentation_before(self.statement.orelse[0])
        new_guard_body = self._comment_line(
            else_indentation, else_comment
        ) + self._lines(else_line + 1, self.statement.end_lineno + 1)
        rest = self._dedented(
            self.header_last_line + 1, else_line, self.body_indentation
        )
        text = self._header_with_negated_test() + new_guard_body + rest
        guard = ast.If(test=self._negated_test(), body=self.statement.orelse, orelse=[])
        return text, [guard, *self.statement.body]


def _verify_syntax_tree(
    old: SourceFile, new: SourceFile, statement: ast.If, replacements: list[ast.stmt]
) -> None:
    """The new tree is the old one with only the intended restructuring."""

    class Restructure(ast.NodeTransformer):
        def visit_If(self, node: ast.If):
            if (node.lineno, node.col_offset) == (
                statement.lineno,
                statement.col_offset,
            ):
                return copy.deepcopy(replacements)
            return self.generic_visit(node)

    expected = Restructure().visit(copy.deepcopy(old.tree))
    if syntax_trees.dump(expected) != syntax_trees.dump(new.tree):
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "The restructured statements are not as intended.",
        )


DESCRIPTOR = RefactoringDescriptor(
    name="introduce-guard-clause",
    help="un-nest an if by leaving early",
    location_kind=AtCursor(),
    request_class=IntroduceGuardClauseRequest,
    run=introduce_guard_clause,
)
