"""Where statements are in source text, for refactorings that move or remove them."""

import ast
import io
import re
import tokenize

from riktigrefactor.protocol import RefusalCodes, RefusalError
from riktigrefactor.workspace import SourceFile

_TRIVIA = re.compile(r"(?:\s|#[^\r\n]*)*")


def is_trivia(text: str) -> bool:
    return _TRIVIA.fullmatch(text) is not None


def statement_start(file: SourceFile, statement: ast.stmt) -> int:
    start = file.start_offset(statement)
    for decorator in getattr(statement, "decorator_list", []):
        start = min(start, file.text.rfind("@", 0, file.start_offset(decorator)))
    return start


def parent_map(tree: ast.AST) -> dict[int, ast.AST]:
    parents: dict[int, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    return parents


def statement_fills_its_lines(file: SourceFile, statement: ast.stmt) -> bool:
    start = statement_start(file, statement)
    line_start = file.line_start_offset(file.position_of_offset(start).line)
    end = file.end_offset(statement)
    line_end = file.line_text_end_offset(file.position_of_offset(end).line)
    return file.text[line_start:start].strip() == "" and is_trivia(file.text[end:line_end])


def newline_of(text: str) -> str:
    if "\r\n" in text:
        return "\r\n"
    return "\n"


def lines_of_statement(file: SourceFile, statement: ast.stmt) -> tuple[int, int]:
    """The offsets of the whole lines of a statement, including its last line ending."""
    first_line = file.position_of_offset(statement_start(file, statement)).line
    last_line = file.position_of_offset(file.end_offset(statement)).line
    if last_line < file.line_count:
        return file.line_start_offset(first_line), file.line_start_offset(last_line + 1)
    return file.line_start_offset(first_line), len(file.text)


def is_fully_parenthesized(text: str) -> bool:
    if not (text.startswith("(") and text.endswith(")")):
        return False
    try:
        tokens = [
            token
            for token in tokenize.generate_tokens(io.StringIO(text).readline)
            if token.type not in (tokenize.NEWLINE, tokenize.NL, tokenize.ENDMARKER, tokenize.COMMENT)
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
    """1-based numbers of lines that begin inside a string token (their text must not be re-indented)."""
    lines: set[int] = set()
    string_token_types = {tokenize.STRING}
    for name in ("FSTRING_MIDDLE", "TSTRING_MIDDLE"):
        if hasattr(tokenize, name):
            string_token_types.add(getattr(tokenize, name))
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type in string_token_types:
                lines.update(range(token.start[0] + 1, token.end[0] + 1))
    except (tokenize.TokenError, SyntaxError):
        raise RefusalError(RefusalCodes.FILE_NOT_PARSEABLE, "The file cannot be tokenized.") from None
    return lines


def end_of_line_with_break(file: SourceFile, line: int) -> int:
    """The offset just after the line's line break, or the end of the text on the last line."""
    if line < file.line_count:
        return file.line_start_offset(line + 1)
    return len(file.text)


def reindented_lines(file: SourceFile, first_line: int, last_line: int, old_indentation: str, new_indentation: str) -> str:
    """The whole lines, each line that starts with `old_indentation` starting with `new_indentation` instead.

    Lines that begin inside a string are kept as they are.
    """
    start = file.line_start_offset(first_line)
    end = end_of_line_with_break(file, last_line)
    untouchable = string_continuation_lines(file.text)
    lines = []
    for number, line in enumerate(io.StringIO(file.text[start:end], newline=""), first_line):
        if number not in untouchable and line.startswith(old_indentation):
            line = new_indentation + line[len(old_indentation) :]
        lines.append(line)
    return "".join(lines)
