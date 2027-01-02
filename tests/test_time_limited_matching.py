"""A selectionPattern that would match for hours is refused after a while."""

from __future__ import annotations

import re
import time

import pytest

from riktigrefactor import time_limited_matching
from riktigrefactor.pattern_matching import SEARCHES
from riktigrefactor.protocol import Location, Position, RefusalError
from riktigrefactor.selection_pattern import check_location_pattern, locate_by_pattern
from riktigrefactor.time_limited_matching import spans_found
from riktigrefactor.workspace import Workspace

PROGRAM = (
    "def f():\n" + "".join(f"    x{i} = {i}\n" for i in range(40)) + "\n\nf()\n"
)
SLOW = "(    x0 = 0\\n(?:    .*\\n)+?    nothing\\n)"
LONE_SURROGATE = chr(0xD800)


@pytest.fixture(autouse=True)
def _short_limit(monkeypatch):
    monkeypatch.setattr(time_limited_matching, "SECONDS_FOR_MATCHING", 2)


def workspace():
    return Workspace.from_texts("root", {"main.py": PROGRAM})


def test_locating_by_a_pattern_that_takes_too_long_is_refused():
    started = time.monotonic()

    with pytest.raises(RefusalError) as refused:
        locate_by_pattern("main.py", SLOW, True, workspace())

    assert refused.value.code == "invalid-selection-pattern"
    assert repr(SLOW) + " takes longer than" in str(refused.value)
    assert time.monotonic() - started < 30


@pytest.mark.parametrize("pattern", [SLOW, SLOW.replace("(", "(?:", 1)])
def test_checking_a_location_with_a_pattern_that_takes_too_long_is_refused(pattern):
    everything = Location("main.py", Position(2, 1), Position(41, 1), pattern)

    with pytest.raises(RefusalError) as refused:
        check_location_pattern(everything, workspace())

    assert refused.value.code == "invalid-selection-pattern"


def test_a_mismatch_is_reported_where_finding_the_other_places_takes_too_long():
    pattern = "x0|    x0 = 0\\n(?:    .*\\n)+?    nothing\\n"
    location = Location("main.py", Position(3, 5), Position(3, 5), pattern)

    with pytest.raises(RefusalError) as refused:
        check_location_pattern(location, workspace())

    assert refused.value.code == "selection-pattern-mismatch"
    assert "Finding where it matches takes too long." in str(refused.value)


@pytest.mark.parametrize(
    "search, target",
    [
        ("match_whole_target", None),
        ("match_whole_target", (0, 2)),
        ("find_one_after_another", None),
        ("find_from_each_start", None),
        ("find_target", (0, 2)),
        ("find_target", (1, 2)),
    ],
)
@pytest.mark.parametrize("text", ["aab\nab é " + LONE_SURROGATE, "ab"])
@pytest.mark.parametrize("pattern", ["(a+)b", "a+b", "^a+b$", "(x)?.+"])
def test_another_process_finds_the_same(search, target, text, pattern):
    compiled = re.compile(pattern, re.DOTALL | re.MULTILINE)
    function = SEARCHES[search]

    assert spans_found(function, compiled, text, target) == function(
        compiled, text, target
    )
