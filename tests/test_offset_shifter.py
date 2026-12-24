"""Where text is after edits, which `verify_edits` asks for each name of a file."""

import time

import pytest

from riktigrefactor.verification import OffsetShifter
from riktigrefactor.workspace import EditSpan

# "0123456789" with "34" replaced by "abc", and "X" inserted before "7".
SHIFTER = OffsetShifter([EditSpan(7, 7, "X"), EditSpan(3, 5, "abc")])


@pytest.mark.parametrize(
    ("before", "after"),
    [(0, 0), (2, 2), (3, None), (4, None), (5, 6), (6, 7), (7, 9), (9, 11)],
)
def test_offset_after_the_edits(before, after):
    assert SHIFTER.shift(before) == after


@pytest.mark.parametrize(
    ("start", "end", "index"),
    [(0, 3, None), (2, 4, 0), (4, 5, 0), (5, 7, None), (6, 8, 1), (7, 9, None)],
)
def test_first_edit_that_touches_text(start, end, index):
    assert SHIFTER.touching_span_index(start, end) == index


def test_bounds_of_the_new_text():
    assert [SHIFTER.new_span_bounds(0), SHIFTER.new_span_bounds(1)] == [(3, 6), (8, 9)]


def test_time_does_not_grow_with_the_square_of_the_number_of_edits():
    count = 30_000
    shifter = OffsetShifter([EditSpan(i * 4, i * 4 + 2, "abc") for i in range(count)])
    start = time.process_time()

    assert shifter.shift(count * 4) == count * 5
    for i in range(count):
        shifter.shift(i * 4 + 2)
        shifter.touching_span_index(i * 4 + 2, i * 4 + 4)
        shifter.new_span_bounds(i)

    assert time.process_time() - start < 10
