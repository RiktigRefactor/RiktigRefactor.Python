"""Locating by pattern: a location given only by its selectionPattern (the specification's protocol.md)."""

import pytest

from inline_approval import verify_inline
from riktigrefactor.protocol import Location, Position, RefusalError
from riktigrefactor.selection_pattern import check_location_pattern, locate_by_pattern
from riktigrefactor.workspace import Workspace

PROGRAM = "def f(a, b):\n    count = 0\n    other = 0\n    return (a +\n            b + count + other)\n"


def workspace_of(text=PROGRAM):
    return Workspace.from_texts("root", {"main.py": text})


def located(pattern, is_range, text=PROGRAM):
    location = locate_by_pattern("main.py", pattern, is_range, workspace_of(text))
    if is_range:
        return f"{location.start.line}:{location.start.column}-{location.end.line}:{location.end.column}"
    assert location.start == location.end
    return f"{location.start.line}:{location.start.column}"


def refusal(pattern, is_range=False, text=PROGRAM):
    with pytest.raises(RefusalError) as refused:
        locate_by_pattern("main.py", pattern, is_range, workspace_of(text))
    return refused.value


@pytest.mark.parametrize(
    "pattern, cursor",
    [
        ("(count) = 0", "2:5"),
        (r"\+ (count)", "5:17"),
        ("^def (f)", "1:5"),
        ("(b)\\):", "1:10"),
    ],
)
def test_a_cursor_is_at_the_start_of_the_group(pattern, cursor):
    assert located(pattern, is_range=False) == cursor


@pytest.mark.parametrize(
    "pattern, range_",
    [
        (r"return \((a \+.*?other)\)", "4:13-5:30"),
        (r"(b \+ count)", "5:13-5:22"),
    ],
)
def test_a_range_is_the_whole_group(pattern, range_):
    assert located(pattern, is_range=True) == range_


@pytest.mark.parametrize("line_break", ["\r\n", "\r"])
def test_positions_are_in_the_file_as_it_is_whatever_its_line_breaks(line_break):
    text = PROGRAM.replace("\n", line_break)
    assert located(r"return \((a \+\n.*?other)\)", is_range=True, text=text) == "4:13-5:30"
    assert located(r"\+ (count)", is_range=False, text=text) == "5:17"


def test_the_location_keeps_the_pattern_and_passes_its_check():
    location = locate_by_pattern("main.py", "(count) = 0", False, workspace_of())
    assert location == Location("main.py", Position(2, 5), Position(2, 5), "(count) = 0")
    check_location_pattern(location, workspace_of())


def test_a_pattern_that_matches_nowhere_is_refused():
    """
    pattern-not-found: The selectionPattern '(total) = 0' matches nowhere in main.py.
    """
    verify_inline(str(refusal("(total) = 0")))


def test_a_pattern_that_matches_more_than_once_is_refused_with_the_places():
    """
    pattern-ambiguous: The selectionPattern '(\\\\w+) = 0' matches 2 times in main.py, at 2:5-2:10, 3:5-3:10.
    """
    verify_inline(str(refusal(r"(\w+) = 0")))


def test_matches_are_counted_as_re_finditer_finds_them_so_they_do_not_overlap():
    assert located("(aa)", is_range=True, text="x = 'aaa'\n") == "1:6-1:8"


def test_a_match_whose_group_takes_no_part_does_not_count():
    assert located("(x)? = 1", is_range=False, text="x = 1\ny = 1\n") == "1:1"


@pytest.mark.parametrize("pattern", ["count = 0", "(count", "(co)(unt)"])
def test_a_pattern_without_exactly_one_group_is_invalid(pattern):
    assert refusal(pattern).code == "invalid-selection-pattern"
