"""Converts between offsets in a text and the positions that `ast` gives."""

import io
import re
import tokenize
from bisect import bisect_right

_LINE_BREAK = re.compile(r"\r\n|\r|\n")
_LONE_CARRIAGE_RETURN = re.compile(r"\r(?!\n)")
_NOT_KNOWN_TO_TOKENIZE = re.compile(r"[^\w\x00-\x7f]")
_LAYOUT = {
    tokenize.COMMENT,
    tokenize.NL,
    tokenize.NEWLINE,
    tokenize.INDENT,
    tokenize.DEDENT,
    tokenize.ENDMARKER,
}


def end_of_match(pattern: "re.Pattern[str]", text: str, start: int) -> int:
    """For a pattern that matches at any place, if only an empty text."""
    found = pattern.match(text, start)
    assert found is not None
    return found.end()


def is_layout(token_type: int) -> bool:
    return token_type in _LAYOUT


def as_tokenized(text: str) -> str:
    """The text of the same length that `tokenize` reads as Python reads the original."""
    # Unlike Python itself, `tokenize` does not end a line at a lone carriage return, and does not know all characters
    # that a name can have.
    return _NOT_KNOWN_TO_TOKENIZE.sub(
        lambda found: "_" if ("a" + found.group()).isidentifier() else found.group(),
        _LONE_CARRIAGE_RETURN.sub("\n", text),
    )


def tokens_of(text: str) -> "list[tokenize.TokenInfo]":
    """Without comments, line breaks and indentation. Raises TokenError or SyntaxError."""
    text = as_tokenized(text)
    lines = io.StringIO(text, newline="").readline
    return [t for t in tokenize.generate_tokens(lines) if not is_layout(t.type)]


class TextPositions:
    def __init__(self, text: str) -> None:
        self.text = text
        self.line_starts = [0] + [m.end() for m in _LINE_BREAK.finditer(text)]

    def offset_of(self, line: int, utf8_column: int) -> int:
        start = self.line_starts[line - 1]
        after = self.text[start : start + utf8_column]
        if after.isascii():
            return start + utf8_column
        return start + len(after.encode("utf-8")[:utf8_column].decode("utf-8"))

    def line_of(self, offset: int) -> int:
        return bisect_right(self.line_starts, offset)

    def utf8_column_of(self, line: int, offset: int) -> int:
        return len(self.text[self.line_starts[line - 1] : offset].encode("utf-8"))
