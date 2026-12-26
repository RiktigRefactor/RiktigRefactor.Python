"""Python selection markers of the test format (see the specification's test-case-format.md).

Single-line selection, as a trailing comment that quotes the selected text:
    total = price * qty + shipping  # [price * qty]
    total = x + x                    # [x]#2      (second occurrence)
    print(count)                     # |count     (cursor at the start of "count"; `|count#2` for the second)
Multi-line selection, as whole lines between two marker lines:
    # [
    a = f(x)
    b = g(a)
    # ]
The marker comment, and the whitespace before it, is removed; the marker lines are removed with their line breaks.
A label gives a further location of the request, by the name of its option; it can come after another marker on a line:
    def area(w, h):  # keep: |area
    a = x + x        # [x]#1 # additionalOccurrences: [x]#2
    # additionalOccurrences: [   (and `# additionalOccurrences: ]` after the last line)
A multi-line selection runs from the start of its first line to the end of the text of its last line.
"""

from __future__ import annotations

import io
import re
import tokenize
from dataclasses import dataclass, field

from riktigrefactor.protocol import ADDITIONAL_OCCURRENCES_OPTION, KEEP_OPTION, Position

_LINE_WITH_BREAK = re.compile(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+")
_RANGE_START_LINE = re.compile(r"^#\s*\[\s*$")
_RANGE_END_LINE = re.compile(r"^#\s*\]\s*$")
_QUOTED_SELECTION = re.compile(r"^#\s?\[(?P<text>.+)\](?:#(?P<occurrence>\d+))?\s*$")
_CURSOR = re.compile(r"^#\s?\|(?P<text>.+?)(?:#(?P<occurrence>\d+))?\s*$")
_LABEL = rf"(?:{ADDITIONAL_OCCURRENCES_OPTION}|{KEEP_OPTION})"
_LABELED = re.compile(rf"^#\s?(?P<label>{_LABEL}):\s*(?=[\[\]|])")
_NEXT_MARKER = re.compile(rf"\s+(?=#\s?(?:{_LABEL}:\s*)?[\[|])")
_POSSIBLE_MARKER = re.compile(rf"#\s?(?:{_LABEL}:\s*)?[\[\]|]")


class MarkerError(ValueError):
    pass


@dataclass(frozen=True)
class Selection:
    """A cursor has `start == end`."""

    start: Position
    end: Position


def may_contain_markers(text: str) -> bool:
    return _POSSIBLE_MARKER.search(text) is not None


def _comment_tokens_by_line(text: str) -> dict[int, tuple[int, str]]:
    comments = {}
    try:
        for token in tokenize.generate_tokens(io.StringIO(text, newline="").readline):
            if token.type == tokenize.COMMENT:
                comments[token.start[0]] = (token.start[1], token.string)
    except (tokenize.TokenError, SyntaxError) as error:
        raise MarkerError(
            f"cannot tokenize the text to find markers: {error}"
        ) from error
    return comments


def _text_without_line_break(line: str) -> str:
    return line.rstrip("\r\n")


def _find_at_word_boundaries(code: str, quoted: str, search_from: int) -> int:
    """The first match of `quoted` from `search_from`; an identifier-like `quoted` must not touch other identifier characters.

    `# |e` therefore finds the name `e` and not the `e` inside `except`; if the line has no such name, the first
    substring match is used, as before.
    """
    if not (quoted[0].isidentifier() or quoted[0].isdigit()) or not (
        quoted[-1].isidentifier() or quoted[-1].isdigit()
    ):
        return code.find(quoted, search_from)
    first_substring = code.find(quoted, search_from)
    index = first_substring
    while index >= 0:
        before = code[index - 1] if index > 0 else ""
        after = code[index + len(quoted)] if index + len(quoted) < len(code) else ""
        if not (before.isalnum() or before == "_") and not (
            after.isalnum() or after == "_"
        ):
            return index
        index = code.find(quoted, index + 1)
    return first_substring


def _nth_occurrence(code: str, quoted: str, occurrence: int, line_number: int) -> int:
    index = -1
    search_from = 0
    for _ in range(occurrence):
        # An explicit `#n` counts plain substring matches, as it always did.
        index = (
            _find_at_word_boundaries(code, quoted, search_from)
            if occurrence == 1
            else code.find(quoted, search_from)
        )
        if index < 0:
            raise MarkerError(
                f"line {line_number}: {quoted!r} does not occur {occurrence} time(s) before the marker"
            )
        search_from = index + len(quoted)
    return index


def strip_markers(text: str) -> tuple[str, Selection | None]:
    """Returns the text without markers and the selection they mark (None if there are no markers)."""
    marked = strip_all_markers(text)
    return marked.text, marked.selection


@dataclass
class MarkedText:
    text: str
    """Without the markers."""
    selection: Selection | None = None
    """What the marker without a label marks."""
    labeled: dict[str, list[Selection]] = field(default_factory=dict)
    """What the other markers mark, by the option that is their label."""

    def add(self, label: str | None, selection: Selection, line_number: int) -> None:
        if label is not None:
            self.labeled.setdefault(label, []).append(selection)
        elif self.selection is None:
            self.selection = selection
        else:
            raise MarkerError(f"line {line_number}: more than one selection")


def _markers_in(comment: str) -> list[tuple[str | None, str]]:
    """The label and the rest of each marker that the comment may be: only a label allows several of them."""
    found: list[tuple[str | None, str]] = []
    parts = [comment]
    if any(_LABELED.match(part) for part in _NEXT_MARKER.split(comment)):
        parts = _NEXT_MARKER.split(comment)
    for part in parts:
        label = _LABELED.match(part)
        if label is None:
            found.append((None, part))
        else:
            found.append((label.group("label"), f"#{part[label.end() :]}"))
    return found


def strip_all_markers(text: str) -> MarkedText:
    if not may_contain_markers(text):
        return MarkedText(text)
    comments = _comment_tokens_by_line(text)
    lines = _LINE_WITH_BREAK.findall(text)
    output_lines: list[str] = []
    marked = MarkedText("")
    open_range: tuple[str | None, int] | None = None
    """The label of a range start marker, and the line after it."""
    for line_number, line in enumerate(lines, start=1):
        comment = comments.get(line_number)
        if comment is None:
            output_lines.append(line)
            continue
        column, comment_text = comment
        line_text = _text_without_line_break(line)
        line_break = line[len(line_text) :]
        is_comment_only = line_text.strip() == comment_text
        found = _markers_in(comment_text)
        label, marker = found[0]
        if is_comment_only and _RANGE_START_LINE.match(marker):
            if open_range is not None:
                raise MarkerError(f"line {line_number}: a second range start marker")
            open_range = label, len(output_lines) + 1
            continue
        if is_comment_only and _RANGE_END_LINE.match(marker):
            if (
                open_range is None
                or open_range[0] != label
                or len(output_lines) < open_range[1]
            ):
                raise MarkerError(
                    f"line {line_number}: a range end marker without selected lines"
                )
            last_line = _text_without_line_break(output_lines[-1])
            selection = Selection(
                Position(open_range[1], 1),
                Position(len(output_lines), len(last_line) + 1),
            )
            marked.add(label, selection, line_number)
            open_range = None
            continue
        matches = [
            (label, _QUOTED_SELECTION.match(marker), _CURSOR.match(marker))
            for label, marker in found
        ]
        if not all(quoted or cursor for _, quoted, cursor in matches):
            output_lines.append(line)
            continue
        if open_range is not None:
            raise MarkerError(f"line {line_number}: more than one selection")
        code = line_text[:column].rstrip()
        output_line_number = len(output_lines) + 1
        for label, quoted, cursor in matches:
            match = quoted or cursor
            assert match is not None
            target = match.group("text")
            occurrence = int(match.group("occurrence") or 1)
            index = _nth_occurrence(code, target, occurrence, line_number)
            start = Position(output_line_number, index + 1)
            end = start
            if quoted:
                end = Position(output_line_number, index + len(target) + 1)
            marked.add(label, Selection(start, end), line_number)
        output_lines.append(code + line_break)
    if open_range is not None:
        raise MarkerError("a range start marker without an end marker")
    marked.text = "".join(output_lines)
    return marked
