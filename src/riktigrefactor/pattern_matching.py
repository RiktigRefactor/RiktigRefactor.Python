"""Finds where a regular expression matches.

`time_limited_matching.py` starts a process with this module alone, so that it starts quickly.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterator


def match_whole_target(
    pattern: re.Pattern[str], text: str, target: tuple[int, int] | None
) -> list[tuple[int, int]]:
    """The target, or else the text, if the pattern matches all of it."""
    start, end = target or (0, len(text))
    return [(start, end)] if pattern.fullmatch(text[start:end]) else []


def find_target(
    pattern: re.Pattern[str], text: str, target: tuple[int, int] | None
) -> list[tuple[int, int]]:
    """The target, if it is the group of a match that starts no later; it looks no further than needed."""
    if target is None:
        return []
    is_found = target in _groups_from_each_start(pattern, text, last_start=target[0])
    return [target] if is_found else []


def find_one_after_another(
    pattern: re.Pattern[str], text: str, _target: tuple[int, int] | None
) -> list[tuple[int, int]]:
    """The group of each match, or the match if the pattern has no group."""
    return [
        match.span(pattern.groups)
        for match in pattern.finditer(text)
        if match.start(pattern.groups) >= 0
    ]


def find_from_each_start(
    pattern: re.Pattern[str], text: str, _target: tuple[int, int] | None
) -> list[tuple[int, int]]:
    """As find_one_after_another, but with the matches that overlap."""
    return list(_groups_from_each_start(pattern, text, last_start=len(text)))


def _groups_from_each_start(
    pattern: re.Pattern[str], text: str, last_start: int
) -> Iterator[tuple[int, int]]:
    for start in range(last_start + 1):
        match = pattern.match(text, start)
        if match is not None and match.start(pattern.groups) >= 0:
            yield match.span(pattern.groups)


SEARCHES = {
    search.__name__: search
    for search in (
        match_whole_target,
        find_one_after_another,
        find_from_each_start,
        find_target,
    )
}


def answer_request() -> None:
    """In the process that `time_limited_matching.py` starts."""
    request = json.loads(sys.stdin.read())
    pattern = re.compile(request["pattern"], request["flags"])
    target = request["target"]
    found = SEARCHES[request["search"]](
        pattern, request["text"], None if target is None else (target[0], target[1])
    )
    sys.stdout.write(json.dumps(found))
