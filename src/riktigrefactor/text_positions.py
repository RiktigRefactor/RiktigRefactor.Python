"""Converts between offsets in a text and the positions that `ast` gives."""

import re
from bisect import bisect_right

_LINE_BREAK = re.compile(r"\r\n|\r|\n")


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
