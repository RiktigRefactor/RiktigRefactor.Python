"""Introduce Parameter: how lists and expressions are written, and which expressions a caller may evaluate."""

from __future__ import annotations

import sys

import pytest

from riktigrefactor.introduce_parameter import introduce_parameter
from riktigrefactor.protocol import (
    IntroduceParameterRequest,
    Refused,
    ReplaceParameterWithValueRequest,
    Success,
)
from riktigrefactor.replace_parameter_with_value import replace_parameter_with_value
from riktigrefactor.workspace import Workspace

PYTHON_3_6 = pytest.mark.skipif(sys.version_info < (3, 6), reason="new in Python 3.6")


def outcome(program: str, name: str = "new", **options: bool) -> str:
    """The new program, or the code of the refusal. The selection is between « and »."""
    start = program.index("«")
    end = program.index("»") - 1
    workspace = Workspace.from_texts(
        ".", {"_main.py": program.replace("«", "").replace("»", "")}
    )
    location = workspace.file("_main.py").location_of_offsets(start, end)
    result = introduce_parameter(
        IntroduceParameterRequest(
            "_main.py", location.start, location.end, name, experimental=True, **options
        ),
        workspace,
    )
    if isinstance(result, Refused):
        return result.reasons[0].code
    return workspace.apply_edits(result.edits)["_main.py"]


@pytest.mark.parametrize(
    ("signature", "expected"),
    [
        ("()", "(new)"),
        ("( )", "(new )"),
        ("(a)", "(a, new)"),
        ("(a,)", "(a, new,)"),
        ("(a: int)", "(a: int, new)"),
        ("(a) -> int", "(a, new) -> int"),
        ("(a=1)", "(a=1, *, new)"),
        ("(a=(1))", "(a=(1), *, new)"),
        pytest.param("(a=(1),)", "(a=(1), *, new,)", marks=PYTHON_3_6),
        ("(*, a)", "(*, a, new)"),
        ("(\n    a,  # one\n)", "(\n    a,  # one\n    new,\n)"),
        ("(\n    a  # one\n)", "(\n    a, new  # one\n)"),
    ],
)
def test_the_new_parameter_comes_last(signature, expected):
    program = f"def f{signature}:\n    return «5»\n"

    assert outcome(program) == f"def f{expected}:\n    return new\n"


@pytest.mark.parametrize(
    ("signature", "expected"),
    [
        ("(a=1)", "(a=1, new=5)"),
        ("(a, *, b)", "(a, *, b, new=5)"),
        ("()", "(new=5)"),
    ],
)
def test_a_parameter_with_a_default_value(signature, expected):
    program = f"def f{signature}:\n    return «5»\n"

    assert (
        outcome(program, use_default_value=True)
        == f"def f{expected}:\n    return new\n"
    )


@pytest.mark.skipif(sys.version_info < (3, 8), reason="new in Python 3.8")
def test_after_positional_only_parameters():
    assert (
        outcome("def f(a, /):\n    return «5»\n")
        == "def f(a, /, new):\n    return new\n"
    )


@pytest.mark.skipif(sys.version_info < (3, 12), reason="new in Python 3.12")
def test_after_type_parameters():
    assert (
        outcome("def f[T: (int, str)](a: T):\n    return «5»\n")
        == "def f[T: (int, str)](a: T, new):\n    return new\n"
    )


@pytest.mark.parametrize(
    ("call", "expected"),
    [
        ("f(1)", "f(1, 5)"),
        ("f((1))", "f((1), 5)"),
        ("f(1,)", "f(1, 5,)"),
        ("f(a=1)", "f(a=1, new=5)"),
        ("f(a=(1))", "f(a=(1), new=5)"),
        ("f(f(1))", "f(f(1, 5), 5)"),
        ("(f)(1)", "(f)(1, 5)"),
        ("[f(i) for i in range(3)]", "[f(i, 5) for i in range(3)]"),
        ("f(lambda: 1)", "f(lambda: 1, 5)"),
        ("f(x for x in y)", "call-not-analyzable"),
        ("f((x for x in y))", "f((x for x in y), 5)"),
        ("f()", "call-not-analyzable"),
        ("f(1, 2)", "call-not-analyzable"),
        ("f(1, b=2)", "call-not-analyzable"),
        ("f(**y)", "call-not-analyzable"),
        ("g(f)", "calls-not-traced"),
    ],
)
def test_each_call_passes_the_expression(call, expected):
    result = outcome(f"def f(a):\n    return «5»\n\n\ny = [1]\nz = {call}\n")

    if expected.endswith(("analyzable", "traced")):
        assert result == expected
    else:
        assert result.endswith(f"\nz = {expected}\n")


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("«1, 2»", "f(x, (1, 2))"),
        ("«(1, 2)»", "f(x, (1, 2))"),
        ("(«1.5»)", "f(x, 1.5)"),
        ("[\n        «1 +\n        a»]", "f(x, 1 +\n        x)"),
        ("«a.b[a:2](a, *a)»", "f(x, x.b[x:2](x, *x))"),
        ("«-a ** 2»", "f(x, -x ** 2)"),
        ("«a if a else [a]»", "f(x, x if x else [x])"),
        ("a + «RATE»", "f(x, RATE)"),
        ("RATE + «RATE.b»", "f(x, RATE.b)"),
        ("print(«print(a)»)", "f(x, print(x))"),
    ],
)
def test_expressions_that_a_caller_can_evaluate(expression, expected):
    program = f"RATE = 3\n\n\ndef f(a):\n    return {expression}\n\n\ndef g(x):\n    return f(x)\n"

    assert outcome(program).endswith(f"    return {expected}\n")


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ("return a.b + «c()»", "evaluation-order-changes"),
        ("b = a.b\n    return «c()»", "evaluation-order-changes"),
        ("c.b = 1\n    return «c()»", "evaluation-order-changes"),
        ("a = 1\n    return «c()»", "evaluation-order-changes"),
        ("global c\n    c = 1\n    return «c.d»", "evaluation-order-changes"),
        ("with a:\n        return «c()»", "evaluated-conditionally"),
        ("for i in a:\n        «c()»", "evaluated-conditionally"),
        ("while «c()»:\n        pass", "statement-not-supported"),
        ("return a and «c()»", "evaluated-conditionally"),
        ("return [«c()» for b in a]", "evaluated-conditionally"),
        ("return lambda: «c()»", "evaluated-conditionally"),
        ("return «c.__secret»", "expression-not-extractable"),
        ("return «[b for b in a]»", "expression-not-extractable"),
        ("return «lambda: a»", "expression-not-extractable"),
        ("return «a.info('ran')»", "expression-not-extractable"),
        ("return «len(c.walk_stack(a.error(1)))»", "expression-not-extractable"),
        ("return «super()»", "dynamic-access-possible"),
        ("return «c.currentframe()»", "expression-not-extractable"),
        pytest.param("return f'{«c»}'", "expression-not-extractable", marks=PYTHON_3_6),
        pytest.param(
            "b: «int» = 1\n    return b",
            "expression-not-extractable",
            marks=PYTHON_3_6,
        ),
        ("'a'\n    «'b'»", "expression-not-extractable"),
        ("later = lambda b=(yield): 0\n    return «c()»", "evaluation-order-changes"),
    ],
)
def test_expressions_that_a_caller_cannot_evaluate(body, code):
    result = outcome(f"import c\n\n\ndef f(a):\n    {body}\n\n\nf(1)\n")

    assert result == code or (code == "dynamic-access-possible" and " " not in result)


@pytest.mark.parametrize(
    "place",
    [
        "return lambda: «5»",
        "return [«5» for b in a]",
        "def inner(b=«5»): return b",
        "class Inner:\n        b = «5»",
        "while «5»:\n        pass",
        "return a and «5»",
        "yield «5»",
        "return(«5»)if a else 1",
    ],
)
def test_a_literal_can_be_anywhere(place):
    result = outcome(f"def f(a):\n    {place}\n\n\nf(1)\n")

    assert result.endswith("\nf(1, 5)\n")
    assert place.replace("«5»", "new") in result


@pytest.mark.parametrize(
    ("caller", "is_accepted"),
    [
        ("def g(x):\n    return f(x, 1)", True),
        ("def g(x):\n    x = 1\n    return f(x, 1)", True),
        ("def g(x):\n    return f(x.y, 1)", False),
        ("def g(x):\n    return f(x(), 1)", False),
        ("def g():\n    return f([], 1)", False),
        ("def g():\n    return f('a', 1)", False),
        ("def g(x):\n    if x:\n        y = 1\n    return f(y, 1)", False),
        ("def g(x):\n    def h(): nonlocal x; x = 2\n    return f(x, h())", False),
        ("class G:\n    x = 1\n    y = f(x, 1)", False),
        ("def g(x):\n    return f(5, 1)", False),
    ],
)
def test_an_argument_that_the_selection_repeats(caller, is_accepted):
    program = f"def f(a, b):\n    return «a() == 5»\n\n\n{caller}\n"

    assert (outcome(program) != "argument-not-repeatable") == is_accepted


@pytest.mark.parametrize(
    ("expression", "argument", "is_accepted"),
    [
        ("a()", "5", False),
        ("a[0]", "'text'", False),
        ("b.c is not a", "5", False),
        ("b.c is a", "None", True),
        ("b.c is a", "x", True),
        ("b.c[a](a)", "5", True),
    ],
)
def test_a_literal_that_python_may_warn_about(expression, argument, is_accepted):
    program = f"def f(a, b):\n    return «{expression}»\n\n\ndef g(x):\n    return f({argument}, x)\n"

    assert (outcome(program) != "argument-not-repeatable") == is_accepted


@pytest.mark.skipif(sys.version_info < (3, 8), reason="new in Python 3.8")
def test_an_argument_that_another_argument_assigns():
    program = (
        "def f(a, b):\n    return «a.c»\n\n\ndef g(x):\n    return f(x, (x := 1))\n"
    )

    assert outcome(program) == "argument-not-repeatable"


@pytest.mark.parametrize(
    ("caller", "is_accepted"),
    [
        ("def g(x):\n    return f(x)", True),
        ("def g(RATE):\n    return f(1)", False),
        ("def g():\n    RATE = 1\n    return lambda: f(RATE)", False),
        ("class G:\n    RATE = 1\n    y = f(1)", False),
        ("[f(1) for RATE in (1, 2)]", False),
        ("def g(print):\n    return f(1)", True),
    ],
)
def test_a_global_at_the_call(caller, is_accepted):
    program = f"RATE = 3\n\n\ndef f(a):\n    return a + «RATE»\n\n\n{caller}\n"

    assert (outcome(program) != "name-differs-at-call") == is_accepted


def test_a_global_that_a_call_may_read_too_early():
    program = "def f(a):\n    if a:\n        return «RATE»\n\n\nf(0)\nRATE = 3\nassert f(1) == 3\n"

    assert outcome(program) == "evaluated-conditionally"


@pytest.mark.parametrize(
    "program",
    [
        "def f(a):\n    new = «5»\n    return a + new\n\n\nf(1)\n",
        'def f():\n    """Doc."""\n    new = «"a"»\n    new = new + "b"\n    return new\n\n\nf()\n',
        "def f(a, *, b):\n    new = «-1»\n    def g(): return new\n    return g\n\n\nf(1, b=2)\n",
    ],
)
def test_the_inverse_gives_back_the_program(program):
    new_program = outcome(program)
    workspace = Workspace.from_texts(".", {"_main.py": new_program})
    parameter = new_program.index("new")
    position = workspace.file("_main.py").position_of_offset(parameter)
    result = replace_parameter_with_value(
        ReplaceParameterWithValueRequest("_main.py", position, experimental=True),
        workspace,
    )

    assert isinstance(result, Success)
    assert workspace.apply_edits(result.edits)["_main.py"] == program.replace(
        "«", ""
    ).replace("»", "")


def test_an_assignment_that_is_the_whole_body():
    program = "def f(a):\n    new = «5»\n\n\nf(1)\n"

    assert outcome(program) == "def f(a, new):\n    pass\n\n\nf(1, 5)\n"


def test_a_call_that_passes_the_name_of_the_new_parameter():
    program = "class A:\n    def f(self):\n        return «5»\n\n\ndef g(a):\n    a.f(new=1)\n"

    assert outcome(program, use_default_value=True) == "call-not-analyzable"


@pytest.mark.parametrize(
    "call",
    [
        "warnings.warn('old')",
        "warn('old')",
        "logging.info('ran')",
        "traceback.extract_stack()",
        "log.info('ran')",
    ],
)
def test_a_call_that_reports_the_function_it_runs_in(call):
    program = (
        "import logging\nimport traceback\nimport warnings\nfrom warnings import warn\n\n"
        f"log = logging.getLogger()\n\n\ndef f():\n    return «{call}»\n\n\nf()\n"
    )

    assert outcome(program) == "expression-not-extractable"


def test_the_logarithm_is_no_logging():
    program = "import math\n\n\ndef f(a):\n    return «math.log(a)»\n\n\nf(1)\n"

    assert outcome(program).endswith("\nf(1, math.log(1))\n")


@pytest.mark.parametrize("name", ["test_price", "pytest_configure"])
def test_pytest_would_look_for_a_fixture(name):
    program = f"def {name}():\n    assert «5»\n"

    assert outcome(program) == "runtime-protocol-name"
    assert outcome(program, use_default_value=True).startswith(f"def {name}(new=5)")
