"""Where statements are in source text, for refactorings that move or remove them."""

from __future__ import annotations

import ast
import functools
import io
import re
import tokenize

from riktigrefactor import newer_syntax
from riktigrefactor.protocol import RefusalCodes, RefusalError
from riktigrefactor.text_positions import end_of_match
from riktigrefactor.workspace import SourceFile

_ENCODING_DECLARATION = re.compile(r"[ \t\f]*#.*?coding[:=][ \t]*[-\w.]+")
_BLANK_LINES = re.compile(r"(?:[ \t]*\r?\n)*")
_TRIVIA = re.compile(r"(?:\s|#[^\r\n]*)*")
_NESTED_SCOPE_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)


def is_trivia(text: str) -> bool:
    return _TRIVIA.fullmatch(text) is not None


def statement_start(file: SourceFile, statement: ast.stmt) -> int:
    start = file.start_offset(statement)
    for decorator in getattr(statement, "decorator_list", []):
        start = min(start, file.text.rfind("@", 0, file.start_offset(decorator)))
    return start


def continues_the_line_before(file: SourceFile, line_start: int) -> bool:
    """Whether a backslash at the end of the line before joins the line at `line_start` to it, so that text inserted
    there would be part of the logical line before. A backslash at the end of a comment also counts.
    """
    return (
        re.search(r"\\(?:\r\n|\r|\n)\Z", file.text[max(0, line_start - 3) : line_start])
        is not None
    )


def start_including_comments_above(file: SourceFile, statement: ast.stmt) -> int:
    """The start of the statement's first line, or of the comment lines above it that are indented as it is.

    A line that starts inside a string, such as the last line of a multi-line string, is not a comment, and neither is
    a shebang or an encoding declaration, which are about the file.
    """
    start = statement_start(file, statement)
    line = file.position_of_offset(start).line
    indented_comment = file.text[file.line_start_offset(line) : start] + "#"
    lines_inside_strings = string_continuation_lines(file.text)
    while line > 1 and line - 1 not in lines_inside_strings:
        previous = file.text[
            file.line_start_offset(line - 1) : file.line_start_offset(line)
        ]
        is_about_the_file = line - 1 <= 2 and (
            previous.startswith("#!") or _ENCODING_DECLARATION.match(previous)
        )
        if not previous.startswith(indented_comment) or is_about_the_file:
            break
        line -= 1
    return file.line_start_offset(line)


def parent_map(tree: ast.AST) -> dict[int, ast.AST]:
    parents: dict[int, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    return parents


@functools.lru_cache(maxsize=2)
def parents_in(file: SourceFile) -> dict[int, ast.AST]:
    return parent_map(file.tree)


@functools.lru_cache(maxsize=2)
def expressions_by_span(file: SourceFile) -> dict[tuple[int, int], ast.expr]:
    """The outermost expression at each start and end offset."""
    found: dict[tuple[int, int], ast.expr] = {}
    for node in ast.walk(file.tree):
        if isinstance(node, ast.expr):
            found.setdefault((file.start_offset(node), file.end_offset(node)), node)
    return found


def statement_fills_its_lines(file: SourceFile, statement: ast.stmt) -> bool:
    start = statement_start(file, statement)
    line_start = file.line_start_offset(file.position_of_offset(start).line)
    end = file.end_offset(statement)
    line_end = file.line_text_end_offset(file.position_of_offset(end).line)
    return file.text[line_start:start].strip() == "" and is_trivia(
        file.text[end:line_end]
    )


def lines_with_endings(text: str) -> list[str]:
    """The lines as the parser counts them; `str.splitlines` also splits at form feeds, U+2028, and the like."""
    return re.findall(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+", text)


def newline_of(text: str) -> str:
    if "\r\n" in text:
        return "\r\n"
    if "\r" in text and "\n" not in text:
        return "\r"
    return "\n"


def lines_of_statement(file: SourceFile, statement: ast.stmt) -> tuple[int, int]:
    """The offsets of the whole lines of a statement, including its last line ending."""
    first_line = file.position_of_offset(statement_start(file, statement)).line
    last_line = file.position_of_offset(file.end_offset(statement)).line
    if last_line < file.line_count:
        return file.line_start_offset(first_line), file.line_start_offset(last_line + 1)
    return file.line_start_offset(first_line), len(file.text)


def end_of_blank_lines(text: str, start: int) -> int:
    return end_of_match(_BLANK_LINES, text, start)


def last_line_of(statement: ast.stmt) -> int:
    assert statement.end_lineno is not None  # it was parsed
    return statement.end_lineno


def is_fully_parenthesized(text: str) -> bool:
    if not (text.startswith("(") and text.endswith(")")):
        return False
    try:
        tokens = [
            token
            for token in tokenize.generate_tokens(io.StringIO(text).readline)
            if token.type
            not in (tokenize.NEWLINE, tokenize.NL, tokenize.ENDMARKER, tokenize.COMMENT)
        ]
    except (tokenize.TokenError, SyntaxError):
        return False
    depth = 0
    for position, token in enumerate(tokens):
        if token.type == tokenize.OP and token.string in ("(", "[", "{"):
            depth += 1
        elif token.type == tokenize.OP and token.string in (")", "]", "}"):
            depth -= 1
            if depth == 0:
                return position == len(tokens) - 1
    return False


def string_continuation_lines(text: str) -> set[int]:
    """1-based numbers of lines that begin inside a string token (their text must not be re-indented).

    That includes the fields of an f-string or t-string, whose source text can become part of the string.
    """
    lines: set[int] = set()
    starts = {
        getattr(tokenize, name, None) for name in ("FSTRING_START", "TSTRING_START")
    }
    ends = {getattr(tokenize, name, None) for name in ("FSTRING_END", "TSTRING_END")}
    open_strings: list[int] = []
    lines_of_text = iter(lines_with_endings(text))
    try:
        for token in tokenize.generate_tokens(lambda: next(lines_of_text, "")):
            if token.type == tokenize.STRING:
                lines.update(range(token.start[0] + 1, token.end[0] + 1))
            elif token.type in starts:
                open_strings.append(token.start[0])
            elif token.type in ends:
                lines.update(range(open_strings.pop() + 1, token.end[0] + 1))
    except (tokenize.TokenError, SyntaxError):
        raise RefusalError(
            RefusalCodes.FILE_NOT_PARSEABLE, "The file cannot be tokenized."
        ) from None
    return lines


def statements_in_the_same_scope(statements: list[ast.stmt]) -> list[ast.stmt]:
    """The statements and those in their blocks, without the bodies of nested functions and classes."""
    found = []
    for statement in statements:
        found.append(statement)
        if isinstance(statement, _NESTED_SCOPE_NODES):
            continue
        for node in ast.iter_child_nodes(statement):
            if isinstance(node, ast.stmt):
                found.extend(statements_in_the_same_scope([node]))
            elif isinstance(node, (ast.ExceptHandler, newer_syntax.match_case)):
                found.extend(statements_in_the_same_scope(node.body))
    return found
