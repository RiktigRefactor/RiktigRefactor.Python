"""Reading TOML, also before Python 3.11, which has no `tomllib`."""

from __future__ import annotations

import re
import sys

if sys.version_info >= (3, 11):
    import tomllib

UNREADABLE = object()
"""In place of a value that the scanner for older versions of Python does not read, such as a number or an array."""


class TomlError(ValueError):
    pass


def read_toml(text: str) -> dict[str, object]:
    if sys.version_info < (3, 11):
        return tables_with_simple_strings(text)
    try:
        return tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError) as error:
        raise TomlError(str(error)) from error


_KEY = r"""(?:[A-Za-z0-9_-]+|"[^"\\\n]*"|'[^'\n]*')"""
_DOTTED_KEY = rf"{_KEY}(?:[ \t]*\.[ \t]*{_KEY})*"
_ONE_KEY = re.compile(_KEY)
_BLANK = re.compile(r"(?:\s|#[^\n]*)*")
_HEADER = re.compile(rf"\[[ \t]*({_DOTTED_KEY})[ \t]*\]")
_HEADER_IN_AN_ARRAY = re.compile(rf"\[\[[ \t]*({_DOTTED_KEY})[ \t]*\]\]")
_ASSIGNMENT = re.compile(rf"({_DOTTED_KEY})[ \t]*=[ \t]*")
_STRING = re.compile(
    r'"""(?:\\.|[^\\])*?"""(?!")'
    r"|'''.*?'''(?!')"
    r'|"(?:\\.|[^"\\\n])*"'
    r"|'[^'\n]*'",
    re.DOTALL,
)
_PART_OF_A_COLLECTION = re.compile(r"""[^\[\]{}"'#]+|#[^\n]*""")
_BARE_VALUE = re.compile(r"[^\s#\[\]{}\"',][^\n#]*")
_END_OF_LINE = re.compile(r"[ \t]*(?:#[^\n]*)?(?:\n|\Z)")


def tables_with_simple_strings(text: str) -> dict[str, object]:
    """The tables, with the strings of one line without escapes, and `UNREADABLE` for every other value."""
    text = text.replace("\r\n", "\n")
    root: dict[str, object] = {}
    table = root
    position = _after_blanks(text, 0)
    while position < len(text):
        in_an_array = _HEADER_IN_AN_ARRAY.match(text, position)
        header = in_an_array or _HEADER.match(text, position)
        assignment = _ASSIGNMENT.match(text, position)
        if header is not None:
            position = header.end()
            keys = _keys(header.group(1))
            if in_an_array:
                table = {}
                _table_at(root, keys[:-1])[keys[-1]] = UNREADABLE
            else:
                table = _table_at(root, keys)
        elif assignment is not None:
            keys = _keys(assignment.group(1))
            end = _end_of_value(text, assignment.end())
            holder = _table_at(table, keys[:-1])
            if keys[-1] in holder:
                raise TomlError(f"{keys[-1]} is given twice")
            holder[keys[-1]] = _simple_string(text[assignment.end() : end])
            position = end
        else:
            raise TomlError(f"line {text.count(chr(10), 0, position) + 1}")
        line_end = _END_OF_LINE.match(text, position)
        if line_end is None:
            raise TomlError(f"line {text.count(chr(10), 0, position) + 1}")
        position = _after_blanks(text, line_end.end())
    return root


def _after_blanks(text: str, position: int) -> int:
    blanks = _BLANK.match(text, position)
    return position if blanks is None else blanks.end()


def _keys(dotted: str) -> list[str]:
    return [key[1:-1] if key[0] in "\"'" else key for key in _ONE_KEY.findall(dotted)]


def _table_at(table: dict[str, object], keys: list[str]) -> dict[str, object]:
    for key in keys:
        inner = table.setdefault(key, {})
        if not isinstance(inner, dict):
            return {}  # below a value that is not read
        table = inner
    return table


def _end_of_value(text: str, start: int) -> int:
    string = _STRING.match(text, start)
    if string is not None:
        return string.end()
    if text[start : start + 1] not in ("[", "{"):
        bare = _BARE_VALUE.match(text, start)
        if bare is None:
            raise TomlError(f"line {text.count(chr(10), 0, start) + 1}")
        return bare.end()
    depth = 0
    position = start
    while position < len(text):
        character = text[position]
        if character in "[{":
            depth += 1
        elif character in "]}":
            depth -= 1
            if depth == 0:
                return position + 1
        else:
            part = _STRING.match(text, position) or _PART_OF_A_COLLECTION.match(
                text, position
            )
            if part is None:
                break
            position = part.end()
            continue
        position += 1
    raise TomlError(f"line {text.count(chr(10), 0, start) + 1}")


def _simple_string(value: str) -> object:
    if value.startswith(('"""', "'''")) or value[0] not in "\"'":
        return UNREADABLE
    if value[0] == '"' and "\\" in value:
        return UNREADABLE
    return value[1:-1]
