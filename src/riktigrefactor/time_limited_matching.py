"""Matches a regular expression for a limited time.

Python cannot interrupt `re`, so a pattern that may take long runs in another process, which can be stopped.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable, List, Optional, Tuple

SECONDS_FOR_MATCHING = 10
# Without the `__init__.py` of the package, which imports much more.
_START = (
    "import sys, types; "
    "package = types.ModuleType('riktigrefactor'); "
    "package.__path__ = [sys.argv[1]]; "
    "sys.modules['riktigrefactor'] = package; "
    "from riktigrefactor.pattern_matching import answer_request; "
    "answer_request()"
)
_ESCAPES_AND_STARTS_OF_GROUPS = re.compile(r"\\.|\(\?", re.DOTALL)

Span = Tuple[int, int]
Search = Callable[["re.Pattern[str]", str, Optional[Span]], List[Span]]


class MatchingTakesTooLongError(Exception):
    pass


def spans_found(
    search: Search, pattern: re.Pattern[str], text: str, target: Span | None = None
) -> list[Span]:
    """What the search, one of `pattern_matching.SEARCHES`, finds.

    Raises `MatchingTakesTooLongError` after `SECONDS_FOR_MATCHING`.
    """
    if not (_may_take_long(pattern) and sys.executable):
        return search(pattern, text, target)
    request = {
        "search": search.__name__,
        "pattern": pattern.pattern,
        "flags": pattern.flags,
        "text": text,
        "target": target,
    }
    try:
        done = subprocess.run(
            [sys.executable, "-I", "-S", "-c", _START, str(Path(__file__).parent)],
            input=json.dumps(request).encode("ascii"),
            capture_output=True,
            timeout=SECONDS_FOR_MATCHING,
            check=True,
        )
    except subprocess.TimeoutExpired as error:
        raise MatchingTakesTooLongError from error
    return [(start, end) for start, end in json.loads(done.stdout.decode("ascii"))]


def _may_take_long(pattern: re.Pattern[str]) -> bool:
    """Whether it repeats something or has alternatives; any other match takes at most one look at each character of it."""
    syntax = _ESCAPES_AND_STARTS_OF_GROUPS.sub("", pattern.pattern)
    return not set("*+?{|").isdisjoint(syntax)
