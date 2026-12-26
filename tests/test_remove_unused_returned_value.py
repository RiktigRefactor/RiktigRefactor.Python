"""Remove Unused Returned Value: how tuples, targets, and annotations are written, and what a caller may do with the value."""

from __future__ import annotations

import sys

import pytest

from riktigrefactor.protocol import Refused, RemoveUnusedReturnedValueRequest
from riktigrefactor.remove_unused_returned_value import remove_unused_returned_value
from riktigrefactor.selection_pattern import locate_by_pattern
from riktigrefactor.workspace import Workspace

ANY_DECORATOR = pytest.mark.skipif(
    sys.version_info < (3, 9), reason="a decorator is a dotted name before Python 3.9"
)

F_STRINGS = pytest.mark.skipif(sys.version_info < (3, 6), reason="needs f-strings")


def outcome(program: str, pattern: str = r"return[ (\[]*\s*(unread)", **options: bool):
    """The new program, or the code of the refusal; and the codes of the warnings."""
    workspace = Workspace.from_texts(".", {"_main.py": program})
    location = locate_by_pattern("_main.py", pattern, False, workspace)
    result = remove_unused_returned_value(
        RemoveUnusedReturnedValueRequest(
            "_main.py", location.start, experimental=True, **options
        ),
        workspace,
    )
    if isinstance(result, Refused):
        return result.reasons[0].code, []
    new_program = workspace.apply_edits(result.edits)["_main.py"]
    return new_program, [warning.code for warning in result.warnings]


def program_with(returned: str, target: str = "unread, b", value: str = "1") -> str:
    return (
        f"def f(x, y):\n    unread = {value}\n    {returned}\n\n\n"
        f"def g(x):\n    {target} = f(x, 2)\n    return b\n"
    )


@pytest.mark.parametrize(
    ("returned", "expected"),
    [
        ("return unread, x", "return x"),
        ("return (unread, x)", "return x"),
        ("return(unread, x)", "return x"),
        ("return (unread, x,)", "return x"),
        ("return unread, x,", "return x"),
        ("return (unread, (x))", "return x"),
        ("return unread, (x, y)", "return (x, y)"),
        ("return unread, [\n        x]", "return [\n        x]"),
        ("return unread, (x +\n        y)", "return (x +\n        y)"),
        ("return (\n        unread,\n        x,\n    )", "return x"),
    ],
)
def test_one_of_two_values(returned, expected):
    new_program, _ = outcome(program_with(returned))

    assert new_program == program_with(expected, "b")


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        ("(unread, b)", "b"),
        ("[unread, b]", "b"),
        ("unread, (b, c)", "(b, c)"),
        ("unread, x.a", "x.a"),
    ],
)
def test_targets_of_two(target, expected):
    new_program, _ = outcome(program_with("return unread, x", target))

    assert new_program == program_with("return x", expected)


@pytest.mark.parametrize(
    ("returned", "target", "expected"),
    [
        ("return unread, x, y", "unread, b, c", "return x, y"),
        ("return x, unread, y", "b, unread, c", "return x, y"),
        ("return x, y, unread", "b, c, unread", "return x, y"),
        ("return (x, y, unread,)", "b, c, unread", "return (x, y,)"),
        (
            "return (\n        unread,\n        x,\n        y,\n    )",
            "unread, b, c",
            "return (\n        x,\n        y,\n    )",
        ),
    ],
)
def test_one_of_three_values(returned, target, expected):
    program = program_with(returned, target)

    new_program, _ = outcome(program, r"return[^=]*?(unread)")

    assert new_program == program_with(expected, "b, c")


def test_parentheses_next_to_one_of_three_values():
    program = program_with("return (unread), x, y", "unread, b, c")

    assert outcome(program, r"\((unread)\)")[0] == "returned-value-layout-not-supported"


def test_a_lost_comment_gives_a_warning():
    program = program_with("return (\n        unread,  # the lead\n        x,\n    )")

    assert outcome(program) == (program_with("return x", "b"), ["comment-lost"])


@pytest.mark.parametrize(
    ("value", "is_plain"),
    [
        ("1", True),
        ("'a' if x else None", True),
        ("x is None", True),
        ("(1, 'a')", True),
        ("x", False),
        ("x + 1", False),
        ("open(x)", False),
        ("[]", False),
        pytest.param("f'{x}'", False, marks=F_STRINGS),
    ],
)
def test_values_whose_end_cannot_be_seen(value, is_plain):
    program = program_with("return unread, x", value=value)

    code, _ = outcome(program)
    allowed, warnings = outcome(program, allow_earlier_release=True)

    assert (code == "value-end-may-matter") is not is_plain
    assert allowed == program_with("return x", "b", value)
    assert warnings == ([] if is_plain else ["earlier-release"])


@pytest.mark.parametrize(
    "annotation",
    [
        "tuple",
        "tuple[int, ...]",
        "'tuple[int, str]'",
        "tuple[int]",
        "Pair",
        "list[int, str]",
    ],
)
def test_annotations_that_do_not_list_the_types(annotation):
    program = program_with("return unread, x").replace(
        "def f(x, y):", f"def f(x, y) -> {annotation}:"
    )

    assert outcome(program)[0] == "returns-not-supported"


@pytest.mark.parametrize(
    "statement",
    [
        "x = unread, b = f(x, 2)",
        "unread, b, c = f(x, 2)",
        "for unread, b in [f(x, 2)]: pass",
        "b = [f(x, 2)]",
        "x.unread, b = f(x, 2)",
        "global unread; unread, b = f(x, 2)",
        "unread, b = f(x, 2); del unread",
        "unread, b = f(x, 2); unread += 1",
        "unread, x[unread] = f(x, 2)",
    ],
)
def test_calls_that_may_use_the_value(statement):
    program = (
        "def f(x, y):\n    unread = 1\n    return unread, x\n\n\n"
        f"def g(x):\n    {statement}\n    return b\n"
    )

    assert outcome(program)[0] == "returned-value-is-used"


@pytest.mark.parametrize(
    "body",
    [
        "try:\n        return unread, x\n    except E:\n        pass",
        "with x:\n        return unread, x",
        "while x:\n        return unread, x",
        "for x in y:\n        return unread, x",
        "return unread, x\n    yield",
        "if x:\n        return unread, x\n    return",
        "if x:\n        return unread, x\n    return 1, x, y",
        "if x:\n        return unread, x\n    return (*y, x)",
    ],
)
def test_functions_that_may_give_something_else(body):
    assert outcome(program_with(body))[0] == "returns-not-supported"


def test_a_return_of_a_nested_function_is_another_one():
    program = program_with("def h():\n        return 5\n    h()\n    return unread, x")

    assert outcome(program)[0] == program.replace("unread, x", "x").replace(
        "unread, b", "b"
    )


@pytest.mark.parametrize(
    "statement",
    [
        "later = lambda a=(yield): 0",
        "def later(a=(yield)): pass",
        "def later(*, a=(yield)): pass",
        pytest.param("@(yield)\n    def later(): pass", marks=ANY_DECORATOR),
        "class Later((yield)): pass",
        "class Later(metaclass=(yield)): pass",
        pytest.param("@(yield)\n    class Later: pass", marks=ANY_DECORATOR),
    ],
)
def test_a_yield_in_the_header_of_a_nested_scope_makes_a_generator(statement):
    program = program_with("return unread, x").replace(
        "    return unread, x", f"    {statement}\n    return unread, x"
    )

    assert outcome(program)[0] == "returns-not-supported"


def program_with_manager(setup: str, manager: str) -> str:
    return (
        f"{setup}\n\n\ndef f(x, y):\n    with {manager}:\n        unread = 1\n        return unread, x\n\n\n"
        "def g(x):\n    unread, b = f(x, 2)\n    return b\n"
    )


CLASS = "class M:\n    def __enter__(self): return self\n"
MANAGER_FUNCTION = "import contextlib\n@contextlib.contextmanager\ndef m():\n"


@pytest.mark.parametrize(
    ("setup", "manager"),
    [
        ("import threading\nlock = threading.Lock()", "lock"),
        ("from threading import Lock\nlock = Lock()", "lock"),
        ("import threading\nlock = threading.Condition()", "lock"),
        ("import sqlite3", "sqlite3.connect('a')"),
        ("import tempfile", "tempfile.TemporaryDirectory() as directory"),
        ("import threading\nlock = threading.Lock()", "lock, open(y) as file"),
        (CLASS + "    def __exit__(self, *a): return False", "M()"),
        (CLASS + "    def __exit__(self, *a): pass\nmanager = M()", "manager"),
        (MANAGER_FUNCTION + "    yield 1", "m()"),
        (MANAGER_FUNCTION + "    with open('a') as f:\n        yield f", "m() as f"),
    ],
)
def test_a_return_inside_with_a_manager_that_suppresses_nothing(setup, manager):
    program = program_with_manager(setup, manager)

    assert outcome(program)[0] == program.replace(
        "return unread, x", "return x"
    ).replace("unread, b =", "b =")


@pytest.mark.parametrize(
    ("setup", "manager"),
    [
        ("lock = make()", "lock"),
        ("import threading\nlock = threading.Lock()\nlock = make()", "lock"),
        (
            "import threading\nlock = threading.Lock()\ndef h(): global lock; lock = 1",
            "lock",
        ),
        ("import threading\nthreading.Lock = Fake\nlock = threading.Lock()", "lock"),
        ("import contextlib", "contextlib.suppress(ValueError)"),
        ("import threading\nlock = threading.Lock()", "lock, x"),
        ("", "x"),
        ("", "x.guard"),
        ("import threading\nlock = threading.Condition(make())", "lock"),
        ("import sqlite3", "sqlite3.connect('a', factory=Other)"),
        ("import sqlite3", "sqlite3.connect('a', **options)"),
        (CLASS + "    def __exit__(self, *a): pass\nsetattr(M, '__exit__', g)", "M()"),
        (CLASS + "    def __exit__(self, *a): return self.ignores", "M()"),
        (CLASS + "    def __exit__(self, *a): pass\nM.__exit__ = ignore", "M()"),
        (CLASS + "    __exit__ = ignore", "M()"),
        (
            CLASS
            + "    def __new__(cls): return other\n    def __exit__(self, *a): pass",
            "M()",
        ),
        ("class Base: pass\n" + CLASS.replace("M:", "M(Base):"), "M()"),
        (
            MANAGER_FUNCTION + "    try:\n        yield\n    except ValueError: pass",
            "m()",
        ),
        (
            MANAGER_FUNCTION + "    try:\n        yield\n    finally:\n        return",
            "m()",
        ),
        (
            MANAGER_FUNCTION
            + "    with contextlib.suppress(ValueError):\n        yield",
            "m()",
        ),
        (MANAGER_FUNCTION + "    yield from other()", "m()"),
    ],
)
def test_a_return_inside_with_a_manager_that_may_suppress_an_exception(setup, manager):
    assert outcome(program_with_manager(setup, manager))[0] == "returns-not-supported"


OWN_LOCK = """import threading


class Store(Base):
    def __init__(self):
        self.lock = threading.Lock()

    def get(self):
        def f():
            with self.lock:
                unread = 1
                return unread, 2

        unread, b = f()
        return b
"""


@pytest.mark.parametrize(
    ("old", "new", "is_accepted"),
    [
        ("(Base)", "", True),
        ("(Base)", "(Base)", False),
        ("(Base):", ":\n    lock = threading.Lock()\n", True),
        ("(Base):", ":\n    lock = make()\n", False),
        ("(Base):", ":\n    def __getattr__(self, name): return 1\n", False),
        ("(Base):", ":\n    def fill(self, a): self.__dict__.update(a)\n", False),
        ("(Base):", ":\n    def fill(self, a): vars(self).update(a)\n", False),
        ("(Base):", ":\n    def fill(self, a): self.lock = a\n", False),
        ("(Base):", ":\n    def fill(self, a): setattr(self, a, 1)\n", False),
        ("(Base):", ":\n    @property\n    def lock(self): return 1\n", False),
        ("self.lock = threading.Lock()", "pass", False),
        ("get(self)", "get(this, self)", False),
        ("class Store(Base)", "class Sub(Store, Base): pass\nclass Store", False),
    ],
)
def test_a_return_inside_with_a_lock_of_the_object(old, new, is_accepted):
    program = OWN_LOCK.replace(old, new).replace("(Base):", ":", old != "(Base)")

    assert (outcome(program)[0] != "returns-not-supported") == is_accepted


@pytest.mark.parametrize(
    ("caller", "is_accepted"),
    [
        ("unread, b = f(x, 2)\n    unread = x", True),
        ("unread = x\n    unread, b = f(x, 2)", False),
        ("unread = x < 3\n    unread, b = f(x, 2)", False),
        ("unread = 3\n    unread, b = f(x, 2)", True),
        ("for i in x:\n        unread, b = f(x, 2)\n        unread = x", False),
        ("for unread in range(3): pass\n    unread, b = f(x, 2)", True),
        ("for unread in range(3):\n        unread, b = f(x, 2)", True),
        ("for unread in x:\n        unread, b = f(x, 2)", False),
    ],
)
def test_what_the_target_held_before(caller, is_accepted):
    program = program_with("return unread, x").replace("unread, b = f(x, 2)", caller)

    result, _ = outcome(program)

    assert (result != "value-end-may-matter") == is_accepted
