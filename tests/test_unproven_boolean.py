"""`allowUnprovenBoolean`: `if verbose:` and `if self.verbose:` in the refactorings that test a condition again, or no longer."""

from __future__ import annotations

import sys
import textwrap

import pytest

from riktigrefactor.introduce_empty_conditional import introduce_empty_conditional
from riktigrefactor.protocol import (
    IntroduceEmptyConditionalRequest,
    Refused,
    ReplaceConditionWithKnownValueRequest,
    Result,
)
from riktigrefactor.replace_condition_with_known_value import (
    replace_condition_with_known_value,
)
from riktigrefactor.selection_pattern import locate_by_pattern
from riktigrefactor.workspace import Workspace


def _outcome(result: Result) -> str:
    if isinstance(result, Refused):
        [reason] = result.reasons
        return reason.code
    warnings = ",".join(warning.code for warning in result.warnings)
    return f"{result.edits[0].new_text} {warnings}".strip()


def introduced(condition: str, *, allow: bool = True, function: str = "f(x)") -> Result:
    workspace = Workspace.from_texts(
        ".", {"main.py": f"def {function}:\n    return 1\n"}
    )
    location = locate_by_pattern("main.py", "(return)", False, workspace)
    return introduce_empty_conditional(
        IntroduceEmptyConditionalRequest(
            "main.py",
            location.start,
            condition,
            experimental=True,
            allow_unproven_boolean=allow,
        ),
        workspace,
    )


@pytest.mark.parametrize(
    "condition",
    ["x", "not x", "x.verbose", "not x.verbose and x", "x is None or x.verbose"],
)
def test_a_flag_is_accepted_with_a_warning(condition):
    assert _outcome(introduced(condition)).startswith(f"if {condition}:\n")
    assert {w.code for w in introduced(condition).warnings} == {"boolean-assumed"}


@pytest.mark.parametrize(
    ("condition", "code"),
    [
        ("x", "truth-not-proven"),
        ("not x", "truth-not-proven"),
        ("x.verbose", "condition-not-supported"),
    ],
)
def test_the_refusal_names_the_option(condition, code):
    [reason] = introduced(condition, allow=False).reasons

    assert reason.code == code
    assert "allowUnprovenBoolean" in reason.suggestion


@pytest.mark.parametrize(
    ("condition", "code"),
    [
        ("x == 1", "equality-not-proven"),
        ("x.kind == 1", "condition-not-supported"),
        ("x.order.verbose", "condition-not-supported"),
        ("x[0]", "condition-not-supported"),
        ("x()", "condition-not-supported"),
        ("x.__secret", "condition-not-supported"),
        ("y.verbose", "variable-not-local"),
    ],
)
def test_what_the_option_does_not_lift(condition, code):
    assert _outcome(introduced(condition)) == code


def test_no_warning_where_the_truth_is_proven():
    program = "def f():\n    x = True\n    return 1\n"
    workspace = Workspace.from_texts(".", {"main.py": program})
    location = locate_by_pattern("main.py", "(return)", False, workspace)

    result = introduce_empty_conditional(
        IntroduceEmptyConditionalRequest(
            "main.py",
            location.start,
            "x",
            experimental=True,
            allow_unproven_boolean=True,
        ),
        workspace,
    )

    assert result.warnings == ()


CLASS = """\
class Report:
    def __init__(self, verbose):
        self.verbose = verbose

    def run(self, lines):
        if self.verbose:
            BETWEEN
            if self.verbose:  # again
                return 1

    def other(self):
        OTHER
"""


def replaced(
    between: str = "pass", other: str = "pass", program: str = CLASS, pattern: str = ""
) -> str:
    program = program.replace("BETWEEN", between).replace("OTHER", other)
    workspace = Workspace.from_texts(".", {"main.py": program})
    pattern = pattern or r"if (self\.verbose):  # again"
    location = locate_by_pattern("main.py", pattern, True, workspace)
    return _outcome(
        replace_condition_with_known_value(
            ReplaceConditionWithKnownValueRequest(
                "main.py",
                location.start,
                location.end,
                experimental=True,
                allow_unproven_boolean=True,
            ),
            workspace,
        )
    )


KNOWN = "True boolean-assumed"


@pytest.mark.parametrize(
    ("between", "other"),
    [
        ("pass", "pass"),
        ("print(lines)", "pass"),
        ("lines.append(self.other())", "pass"),
        ("pass", "self.verbose = False"),
        ("x = lines", "self.verbose = False"),
        ("x = lines is None", "self.verbose = False"),
        ("x = -1", "self.verbose = False"),
        ("x = self.verbose", "self.verbose = False"),
        ("print(lines)", "print(self.verbose)"),
        ("print(lines)", "return Report(False)"),
    ],
)
def test_an_attribute_that_nothing_in_between_changes(between, other):
    assert replaced(between, other) == KNOWN


@pytest.mark.parametrize(
    ("between", "other"),
    [
        ("self.verbose = False", "pass"),
        ("lines.verbose = False", "pass"),
        ("del self.verbose", "pass"),
        ("self.verbose += 1", "pass"),
        ("self.other()", "self.verbose = False"),
        ("self.other()", "for self.verbose in [1]: pass"),
        ("self.other()", "global verbose; verbose = False"),
        ("print(lines)", "self.verbose = False"),
        ("lines + lines", "self.verbose = False"),
        ("x = -lines", "self.verbose = False"),
        ("x = ~lines", "self.verbose = False"),
        ("x = lines[0]", "self.verbose = False"),
        ("x = lines.size", "self.verbose = False"),
        ("x = lines.verbose", "self.verbose = False"),
        pytest.param(
            "x = f'{lines}'",
            "self.verbose = False",
            marks=pytest.mark.skipif(
                sys.version_info < (3, 6), reason="new in Python 3.6"
            ),
        ),
        ("x = 1 in lines", "self.verbose = False"),
        ("x, y = lines", "self.verbose = False"),
        ("x = [*lines]", "self.verbose = False"),
        ("x = lines and 1", "self.verbose = False"),
        ("x = 1 if lines else 2", "self.verbose = False"),
        ("x += lines", "self.verbose = False"),
        ("lines.x = 1", "self.verbose = False"),
        ("x = lines == 1", "self.verbose = False"),
        ("x = not lines", "self.verbose = False"),
        ("self.other()", "self.__init__(False)"),
        ("self.other()", "Report.__init__(self, False)"),
        ("self.other()", "getattr(self, '__init__')(False)"),
        ("self = lines", "pass"),
    ],
)
def test_an_attribute_that_may_change_in_between(between, other):
    assert replaced(between, other) == "variable-may-change"


def test_a_loop_around_the_repeat_runs_the_code_after_it_too():
    program = textwrap.dedent("""\
        def f(x):
            if x.verbose:
                for _ in range(2):
                    if x.verbose:  # again
                        pass
                    x.verbose = False
        """)

    assert (
        replaced(program=program, pattern=r"if (x\.verbose):  # again")
        == "variable-may-change"
    )


def test_in_the_init_that_sets_the_attribute():
    program = textwrap.dedent("""\
        class Base:
            def __init__(self):
                self.verbose = False

        class Report(Base):
            def __init__(self, verbose):
                self.verbose = verbose
                if self.verbose:
                    super().__init__()
                    if self.verbose:  # again
                        pass
        """)

    assert replaced(program=program) == "variable-may-change"


def test_another_attribute_or_object_says_nothing():
    program = "def f(x, y):\n    if x.verbose:\n        if AGAIN:  # again\n            pass\n"
    for again in ("x.quiet", "y.verbose", "x"):
        assert (
            replaced(
                program=program.replace("AGAIN", again),
                pattern=r"        if (\S*):  # again",
            )
            == "condition-not-known"
        )


def test_the_value_of_a_flag_is_not_replaced():
    program = "def f(x):\n    if x.verbose:\n        return x.verbose\n"

    assert (
        replaced(program=program, pattern=r"return (x\.verbose)")
        == "condition-value-is-used"
    )


def test_a_variable():
    program = "def f(x):\n    if not x:\n        if x:\n            return 1\n"

    assert (
        replaced(program=program, pattern=r"\n        if (x)")
        == "False boolean-assumed"
    )
