"""Names of methods that the program computes, for `unittest.TestCase` and for format strings."""

import sys

import pytest

from riktigrefactor import Position, RenameRequest, Workspace
from riktigrefactor.rename import rename

A_TEST_CASE = """
import unittest
class OrderTest(unittest.TestCase):
    def total(self): pass
    def test_one(self): pass
class Other(OrderTest):
"""
AN_OBJECT_IN_ANOTHER = """
import collections, logging
class Order:
    def total(self): pass
class Invoice:
    def __init__(self): self.order = Order()
"""


def _is_accepted(code):
    line = code.split("\n").index("    def total(self): pass") + 1
    request = RenameRequest(
        "main.py", Position(line, 9), "amount", allow_open_class=True
    )
    result = rename(request, Workspace.from_texts("/w", {"main.py": code}))
    return result.status == "success"


@pytest.mark.parametrize(
    ("body_of_other", "statement", "is_accepted"),
    [
        ("pass", "OrderTest('test_one').run()", True),
        ("pass", "OrderTest().run()", True),
        ("pass", "OrderTest(name).run()", False),
        ("pass", "OrderTest(methodName=name).run()", False),
        ("pass", "OrderTest(*names).run()", False),
        ("pass", "Other(name).run()", False),
        ("pass", "unittest.main()", True),
        ("pass", "unittest.main(argv=['x', 'OrderTest'])", True),
        ("pass", "unittest.main(argv=['x', name])", False),
        ("pass", "unittest.main(defaultTest=name)", False),
        ("def test_two(self): type(self)(name).run()", "", False),
        ("def __init__(self, *a): super().__init__(*a)", "Other('test_one')", True),
        ("def __init__(self, *a): super().__init__(*a)", "Other(name)", False),
        ("def __init__(self): super().__init__(name)", "Other()", False),
        (
            "def __init__(self): unittest.TestCase.__init__(self, name)",
            "Other()",
            False,
        ),
    ],
)
def test_test_case_that_gets_a_name(body_of_other, statement, is_accepted):
    code = f"{A_TEST_CASE}    {body_of_other}\n{statement}\n"
    assert _is_accepted(code) == is_accepted


@pytest.mark.parametrize(
    ("statement", "is_accepted"),
    [
        ("'{0.order}'.format(Invoice())", True),
        ("text = '{0.order}'\ntext.format(Invoice())", True),
        ("def show(text): text.format(str(3), len('a'), b=1)", True),
        ("('{0.order.' + name + '}').format(Invoice())", False),
        ("text = '{0.' + name + '}'\ntext.format(Invoice())", False),
        ("def show(text): text.format(Invoice())", False),
        ("('{a.' + name + '}').format(a=Invoice())", False),
        ("('{a.' + name + '}').format_map({'a': Invoice()})", False),
        pytest.param(
            "f'{{0.{name}}}'.format(Invoice())",
            False,
            marks=pytest.mark.skipif(
                sys.version_info < (3, 6), reason="new in Python 3.6"
            ),
        ),
        ("str.format('{0.' + name + '}', Invoice())", False),
        ("str.format('{0.order}', Invoice())", True),
        ("show = ('{0.' + name + '}').format", False),
        ("map(str.format, names)", False),
        (
            "class Log(logging.Formatter):\n    def format(self, r): return super().format(r)",
            True,
        ),
        (
            "class Text(collections.UserString):\n    def show(self): self.format(Invoice())",
            False,
        ),
        ("logging.Formatter(name)", True),
        ("logging.Formatter('{message}', style='{')", True),
        ("logging.Formatter(name, style='$')", True),
        ("logging.Formatter(name, style='{')", False),
        ("logging.Formatter(name, None, '{')", False),
        ("logging.Formatter(name, style=style)", False),
        ("logging.basicConfig(format=name, style='{')", False),
        ("logging.basicConfig(**options)", False),
        ("logging.StrFormatStyle(name)", False),
        (
            "class Log(logging.Formatter):\n    def __init__(self, f): super().__init__(f, style='{')",
            False,
        ),
    ],
)
def test_format_string(statement, is_accepted):
    assert _is_accepted(f"{AN_OBJECT_IN_ANOTHER}{statement}\n") == is_accepted
