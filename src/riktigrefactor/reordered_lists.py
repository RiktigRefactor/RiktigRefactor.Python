"""Rewrites a list between parentheses, such as arguments or parameters, with its items in other places.

The commas and the whitespace stay where they are, and the comments beside an item move with it.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Callable

from riktigrefactor.workspace import SourceFile

_NOT_SIGNIFICANT = re.compile(r"\s+|\\(?:\r\n|\r|\n)|#[^\r\n]*")
_COMMENT = re.compile(r"#[^\r\n]*")
_LINE = re.compile(r"([^\r\n]*)(\r\n|\r|\n)")

TextOf = Callable[[int, int], str]
"""The new text of the code between two offsets."""


def significant_characters(text: str, start: int, end: int) -> Iterator[int]:
    """The offsets of what is not whitespace, a comment, or a line continuation, in text without strings."""
    position = start
    while position < end:
        skipped = _NOT_SIGNIFICANT.match(text, position, end)
        if skipped is not None:
            position = skipped.end()
        else:
            yield position
            position += 1


def end_with_closing_parentheses(text: str, end: int, count: int) -> int:
    """Where the code that ends at `end` ends with `count` closing parentheses after it."""
    if count == 0:
        return end
    for position in significant_characters(text, end, len(text)):
        if text[position] != ")":
            break
        count -= 1
        if count == 0:
            return position + 1
    raise ValueError("the parentheses around an expression are not balanced.")


@dataclass
class ListItem:
    start: int
    end: int
    """With the parentheses around it."""
    prefix: str = ""
    """What to write before the item, such as `name=`."""
    needs_parentheses: bool = False


@dataclass
class _Comments:
    above: list[str]
    """Whole lines, without their indentation."""
    after: str
    """At the end of the item's last line, with the spaces before it."""


@dataclass
class _Gap:
    """The text between two items, or between an item and a parenthesis."""

    first_line: str
    comment_on_first_line: str
    lines_between: list[str]
    """Whole lines with their line endings, without the comment lines right above the next item."""
    comments_above_next: list[str]
    last_line: str | None
    """What is before the next item on its line, or None when that is the first line."""
    line_ending: str


def _gap(text: str) -> _Gap:
    if "\\" in _COMMENT.sub("", text):
        return _Gap(text, "", [], [], None, "")  # no comment can follow a backslash
    lines = _LINE.findall(text)
    rest = text[sum(len(line) + len(ending) for line, ending in lines) :]
    if not lines:
        return _Gap(text, "", [], [], None, "")
    first, first_ending = lines[0]
    code, hash_sign, comment = first.partition("#")
    stripped = code.rstrip()
    between = lines[1:]
    comments: list[str] = []
    while between and between[-1][0].lstrip().startswith("#"):
        comments.insert(0, between.pop()[0].strip())
    if hash_sign:
        code, comment = stripped, code[len(stripped) :] + hash_sign + comment
    return _Gap(
        code,
        comment,
        [line + ending for line, ending in between],
        comments,
        rest,
        first_ending,
    )


def _text_of_gap(gap: _Gap) -> str:
    if gap.last_line is None:
        return gap.first_line
    indentation = gap.last_line[: len(gap.last_line) - len(gap.last_line.lstrip())]
    lines_above = [
        indentation + comment + gap.line_ending for comment in gap.comments_above_next
    ]
    return "".join(
        [
            gap.first_line,
            gap.comment_on_first_line,
            gap.line_ending,
            *gap.lines_between,
            *lines_above,
            gap.last_line,
        ]
    )


@dataclass
class ReorderedList:
    file: SourceFile
    start: int
    """After the opening parenthesis."""
    end: int
    """Before the closing parenthesis."""
    items: list[ListItem]
    new_order: Sequence[int]
    """For each place, the index of the item that comes there."""
    comments_stay: bool = field(default=False, init=False)
    """Whether a comment beside an item that moves had to stay where it was."""

    def __post_init__(self) -> None:
        self._gaps = self._new_gaps()

    def _original_gaps(self) -> list[tuple[int, int]]:
        starts = [self.start, *(item.end for item in self.items)]
        ends = [*(item.start for item in self.items), self.end]
        return list(zip(starts, ends))

    def _new_gaps(self) -> list[str]:
        text = self.file.text
        original = [text[start:end] for start, end in self._original_gaps()]
        moved_places = [
            place for place, index in enumerate(self.new_order) if place != index
        ]
        gaps = [_gap(gap) for gap in original]
        comments = [
            _Comments(
                gaps[place].comments_above_next, gaps[place + 1].comment_on_first_line
            )
            for place in range(len(self.items))
        ]
        if not any(
            comments[place].above or comments[place].after for place in moved_places
        ):
            return original
        for place in moved_places:
            moved = self._comments_at(
                comments[self.new_order[place]],
                has_line_before=gaps[place].last_line is not None,
                has_line_after=gaps[place + 1].last_line is not None,
            )
            if moved is None:
                self.comments_stay = True
                return original
            gaps[place].comments_above_next = moved.above
            gaps[place + 1].comment_on_first_line = moved.after
        return [_text_of_gap(gap) for gap in gaps]

    @staticmethod
    def _comments_at(
        comments: _Comments, has_line_before: bool, has_line_after: bool
    ) -> _Comments | None:
        """The comments at a place with or without a line of its own; None when there is no place for them."""
        above, after = list(comments.above), comments.after
        if after and not has_line_after:
            above.append(after.strip())
            after = ""
        if above and not has_line_before:
            if after or len(above) > 1 or not has_line_after:
                return None
            after = "  " + above.pop()
        return _Comments(above, after)

    def replacement(self, text_of: TextOf) -> tuple[int, int, str] | None:
        """The span to replace and its new text, or None when nothing changes; `text_of` gives the text of an item."""
        pieces: list[tuple[int, int, str, bool]] = []
        original_gaps = self._original_gaps()
        for place, (start, end) in enumerate(original_gaps):
            gap = self._gaps[place]
            pieces.append((start, end, gap, gap != self.file.text[start:end]))
            if place < len(self.items):
                index = self.new_order[place]
                item, old = self.items[index], self.items[place]
                new_text = text_of(item.start, item.end)
                if item.needs_parentheses:
                    new_text = f"({new_text})"
                is_changed = index != place or bool(item.prefix)
                pieces.append((old.start, old.end, item.prefix + new_text, is_changed))
        changed = [index for index, piece in enumerate(pieces) if piece[3]]
        if not changed:
            return None
        replaced = pieces[changed[0] : changed[-1] + 1]
        return replaced[0][0], replaced[-1][1], "".join(piece[2] for piece in replaced)


class NestedReplacements:
    """The edits of lists that may be inside items of one another."""

    def __init__(self, lists: Sequence[ReorderedList]) -> None:
        self.lists = sorted(lists, key=lambda one: (one.start, -one.end))

    def replacements(self) -> list[tuple[SourceFile, int, int, str]]:
        """The spans to replace, which do not overlap."""
        files = {one.file.path: one.file for one in self.lists}
        return [
            (file, *replacement)
            for file in files.values()
            for replacement in self._replacements_in(file, 0, len(file.text))
        ]

    def _replacements_in(
        self,
        file: SourceFile,
        start: int,
        end: int,
        around: ReorderedList | None = None,
    ) -> list[tuple[int, int, str]]:
        """Those of the lists between the offsets, which are inside an item of the list `around`."""
        found: list[tuple[int, int, str]] = []
        for one in self.lists:
            is_outside = one.file is not file or one.start < start or one.end > end
            if (
                is_outside
                or one is around
                or any(
                    replaced_start <= one.start and one.end <= replaced_end
                    for replaced_start, replaced_end, _ in found
                )
            ):
                continue
            replacement = one.replacement(functools.partial(self._new_text, one))
            if replacement is not None:
                found.append(replacement)
        return sorted(found)

    def _new_text(self, around: ReorderedList, start: int, end: int) -> str:
        text = around.file.text
        pieces = []
        position = start
        for replaced_start, replaced_end, new_text in self._replacements_in(
            around.file, start, end, around
        ):
            pieces += [text[position:replaced_start], new_text]
            position = replaced_end
        return "".join([*pieces, text[position:end]])
