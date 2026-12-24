"""Simplify Constant Condition: the selectionPattern, and layouts a test case cannot show (its marker is a comment)."""

from riktigrefactor.protocol import (
    Position,
    Refused,
    SimplifyConstantConditionRequest,
    Success,
)
from riktigrefactor.simplify_constant_condition import simplify_constant_condition
from riktigrefactor.workspace import Workspace


def simplified(text: str, line: int = 1, column: int = 1) -> str:
    workspace = Workspace.from_texts(".", {"main.py": text})
    result = simplify_constant_condition(
        SimplifyConstantConditionRequest(
            "main.py", Position(line, column), experimental=True
        ),
        workspace,
    )
    if isinstance(result, Refused):
        return result.reasons[0].code
    return workspace.apply_edits(result.edits)["main.py"]


def test_the_pattern_names_the_if_keyword():
    workspace = Workspace.from_texts(".", {"main.py": "if 1 == 1:\n    print(1)\n"})
    matching = SimplifyConstantConditionRequest(
        "main.py",
        Position(1, 1),
        selection_pattern=r"(if) 1 == 1",
        experimental=True,
    )
    assert isinstance(simplify_constant_condition(matching, workspace), Success)
    other = SimplifyConstantConditionRequest(
        "main.py",
        Position(1, 1),
        selection_pattern="while",
        experimental=True,
    )
    assert (
        simplify_constant_condition(other, workspace).reasons[0].code
        == "selection-pattern-mismatch"
    )


def test_a_comment_on_the_header_would_be_lost():
    assert simplified("if 1:  # always\n    print(1)\n") == "comment-would-be-lost"


def test_a_comment_between_the_dropped_body_and_else_would_be_lost():
    assert (
        simplified("if 0:\n    print(1)\n    # end\nelse:\n    print(2)\n")
        == "comment-would-be-lost"
    )


def test_a_comment_between_the_kept_body_and_else_stays():
    assert (
        simplified("if 1:\n    print(1)\n    # end\nelse:\n    print(2)\n")
        == "print(1)\n# end\n"
    )


def test_windows_line_breaks_are_kept():
    assert (
        simplified("if 0:\r\n    print(1)\r\nelse:\r\n    print(2)\r\n")
        == "print(2)\r\n"
    )


def test_the_cursor_anywhere_in_the_header():
    assert simplified("if 1 == 1:\n    print(1)\n", column=6) == "print(1)\n"


def test_the_cursor_in_the_body_is_not_on_an_if():
    assert (
        simplified("if 1:\n    print(1)\n", line=2, column=5) == "not-an-if-statement"
    )


def test_a_module_left_empty_has_no_pass():
    assert simplified("if 0:\n    print(1)\n") == ""


def test_a_comment_after_lines_that_end_in_a_lone_carriage_return_would_be_lost():
    lines_that_end_in_a_carriage_return = "a = 1\rb = 2\rc = 3\rd = 4\r"
    text = lines_that_end_in_a_carriage_return + "if 0:\n    print(1)  # why\n"
    assert simplified(text, line=5) == "comment-would-be-lost"


def test_a_comment_that_stays_after_lines_that_end_in_a_lone_carriage_return():
    lines_that_end_in_a_carriage_return = "a = 1\rb = 2\rc = 3\rd = 4\r"
    text = (
        lines_that_end_in_a_carriage_return
        + "if 0:\n    print(1)\nprint(2)\nprint(3)\nprint(4)\nprint(5)  # why\n"
    )
    kept = "print(2)\nprint(3)\nprint(4)\nprint(5)  # why\n"
    assert simplified(text, line=5) == lines_that_end_in_a_carriage_return + kept
