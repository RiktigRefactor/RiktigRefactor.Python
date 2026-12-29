"""The warning `comment-lost`: a refactoring drops a comment that it cannot keep, and says so, instead of refusing."""

import sys
import textwrap

import pytest

from riktigrefactor.protocol import Location, Position, RefusalError, Success
from riktigrefactor.refactorings import REFACTORINGS_BY_NAME
from riktigrefactor.workspace import Workspace


def refactor(name, program, at, end=None, more_files=(), **options):
    """The new text of the program, and the line of each lost comment or docstring."""
    files = {"app.py": textwrap.dedent(program), **dict(more_files)}
    refactoring = REFACTORINGS_BY_NAME[name]
    location = Location("app.py", Position(*at), Position(*(end or at)))
    workspace = Workspace.from_texts("/project", files)
    result = refactoring.run(
        refactoring.request_from_protocol(location, {**options, "experimental": True}),
        workspace,
    )
    assert isinstance(result, Success), result
    lost = [w.location.start.line for w in result.warnings if w.code == "comment-lost"]
    return {**files, **workspace.apply_edits(result.edits)}, lost


refused_before_python_3_7 = pytest.mark.skipif(
    sys.version_info < (3, 7), reason="earlier versions may test an operand twice"
)


@refused_before_python_3_7
@pytest.mark.parametrize(
    ("condition", "joined"),
    [
        (("if (  # first\n        a):", "if b:"), "if (  # first\n        a and b):"),
        (("if a:", "if (b  # last\n        ):"), "if (a and b  # last\n    ):"),
        (("if (a or  # why\n        c):", "if b:"), "if (a or  # why\n        c) and b:"),
    ],
)  # fmt: skip
def test_comments_in_the_conditions_of_nested_ifs_stay(condition, joined):
    outer, inner = condition
    program = f"def f(a, b, c):\n    {outer}\n        {inner}\n            return 1\n"
    files, lost = refactor("join-nested-ifs", program, (2, 5))
    assert files["app.py"] == f"def f(a, b, c):\n    {joined}\n        return 1\n"
    assert lost == []


@refused_before_python_3_7
def test_a_comment_after_the_outer_header_is_lost():
    program = "def f(a, b):\n    if a:  # why\n        if b:  # and why\n            return 1\n"
    files, lost = refactor("join-nested-ifs", program, (2, 5))
    assert files["app.py"] == (
        "def f(a, b):\n    if a and b:  # and why\n        return 1\n"
    )
    assert lost == [2]


@refused_before_python_3_7
def test_a_comment_inside_an_operand_of_and_stays():
    program = """\
        def f(a, b, c):
            if ((a or  # why
                 b)  # lost
                    and c):
                return 1
        """
    files, lost = refactor("split-and-condition", program, (2, 5))
    assert files["app.py"] == textwrap.dedent("""\
        def f(a, b, c):
            if (a or  # why
                 b):
                if c:
                    return 1
        """)
    assert lost == [3]


def test_deleting_a_function_loses_its_docstring_and_the_comments_above_it():
    program = """\
        #!/usr/bin/env python
        # What one is.
        def one():
            '''One.'''
            return 1


        def two():
            return one() + 1
        """
    files, lost = refactor("inline-function", program, (3, 5), inlineAll=True)
    assert files["app.py"] == ("#!/usr/bin/env python\ndef two():\n    return 1 + 1\n")
    assert sorted(lost) == [2, 4]


def test_the_comments_above_a_function_move_with_it():
    program = "import lib\n\n\n# Doubles.\ndef double(n):\n    return n * 2\n"
    files, lost = refactor(
        "move-to-module",
        program,
        (5, 5),
        more_files={"lib.py": "A = 1\n"},
        target="lib",
    )
    assert files["lib.py"] == (
        "A = 1\n\n\n# Doubles.\ndef double(n):\n    return n * 2\n"
    )
    assert lost == []


def test_a_comment_on_a_rewritten_import_is_lost():
    more = {"lib.py": "def f():\n    return 1\n", "other.py": ""}
    program = "import lib\nfrom lib import f  # why\n\nf()\n"
    files = {"app.py": program, **more}
    workspace = Workspace.from_texts("/project", files)
    refactoring = REFACTORINGS_BY_NAME["move-to-module"]
    position = Position(1, 5)
    options = {"target": "other", "experimental": True}
    result = refactoring.run(
        refactoring.request_from_protocol(
            Location("lib.py", position, position), options
        ),
        workspace,
    )
    assert isinstance(result, Success), result
    assert "from other import f" in workspace.apply_edits(result.edits)["app.py"]


@pytest.mark.parametrize(
    ("name", "program", "at", "options", "expected", "lines"),
    [
        ("remove-unused-import", "import json  # noqa\nx = 1\n", (1, 8), {}, "x = 1\n", [1]),
        ("remove-unused-import", "from json import (dump,  # a\n                  dumps)\ndumps(1)\n", (1, 19), {}, "from json import (dumps)\ndumps(1)\n", [1]),
        ("make-method-static", "class C:\n    def f(self, a=1):\n        return a\n\n    def g(self):\n        return self.f(  # one\n            1) + self.f(  # two\n        )\n", (2, 9), {"receiverName": "self"}, "class C:\n    @staticmethod\n    def f(self, a=1):\n        return a\n\n    def g(self):\n        return C.f(self,  # one\n            1) + C.f(self)\n", [7]),
        ("convert-to-instance-method", "def f(c, a):\n    return a\n\n\nclass C:\n    def g(self):\n        return f(  # one\n            self,  # two\n            1)\n", (1, 5), {"receiver": "c"}, "class C:\n    def g(self):\n        return self.f(  # one\n            1)\n\n    def f(c, a):\n        return a\n", [8]),
        ("remove-dead-assignment", "def f():\n    a = 1  # why\n    return 2\n", (2, 5), {}, "def f():\n    return 2\n", [2]),
        ("unroll-loop", "for i in range(1):  # once\n    print(i)\n", (1, 1), {}, "i = 0\nprint(i)\n", [1]),
        ("replace-parameter-with-value", "def f(a,  # one\n      b):\n    return a + b\n\n\nf(1,  # uno\n  2)\n", (1, 7), {}, "def f(b):\n    a = 1\n    return a + b\n\n\nf(2)\n", [1, 6]),
        ("replace-duplicate-function", "def a():\n    return 1\n\n\n# Same.\ndef b():\n    return 1  # one\n\n\nb()\n", (6, 5), {"keepName": "a"}, "def a():\n    return 1\n\n\na()\n", [5, 7]),
    ],
)  # fmt: skip
def test_what_goes_away_loses_its_comments(name, program, at, options, expected, lines):
    files, lost = refactor(name, program, at, **options)
    assert files["app.py"] == expected
    assert lost == lines


@pytest.mark.parametrize(
    ("name", "options"),
    [
        ("remove-dead-assignment", {}),
        ("remove-comment", {}),
        ("change-comment", {"newText": "# because"}),
    ],
)
def test_a_layout_that_tokenize_may_not_read_never_crashes(name, options):
    """Before Python 3.12, `tokenize` rejects a backslash at the start of a line before an indented one, and Python 3.9
    and later run it.
    """
    program = "def f(a):\n    unused = 1  # why\n    a += 1\n\\\n    if a:\n        return 1\n    return 2\n"
    try:
        workspace = Workspace.from_texts("/project", {"app.py": program})
    except RefusalError:
        assert sys.version_info < (3, 9)
        return
    start, end = Position(2, 5), Position(2, 5)
    if name != "remove-dead-assignment":
        start, end = Position(2, 17), Position(2, 22)
    refactoring = REFACTORINGS_BY_NAME[name]
    location = Location("app.py", start, end)
    request = refactoring.request_from_protocol(
        location, {**options, "experimental": True}
    )

    result = refactoring.run(request, workspace)

    if sys.version_info < (3, 12):
        assert [reason.code for reason in result.reasons] == ["file-not-parseable"]
    else:
        assert isinstance(result, Success)
