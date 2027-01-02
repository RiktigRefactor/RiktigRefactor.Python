"""A docstring or comment that mentions a function or attribute does not make the tool expect its use."""

import textwrap

import pytest

from riktigrefactor.protocol import Position, RenameRequest, Success
from riktigrefactor.rename import rename
from riktigrefactor.workspace import Workspace


def rename_succeeds(program, position, new_name, **options):
    workspace = Workspace.from_texts("/project", {"main.py": textwrap.dedent(program)})
    request = RenameRequest("main.py", position, new_name, **options)
    return isinstance(rename(request, workspace), Success)


@pytest.mark.parametrize(
    ("other_code", "is_renamed"),
    [
        ("# not with testMethodPrefix", True),
        ("loader.testMethodPrefix = 'check'", False),
    ],
)
def test_the_prefix_by_which_unittest_finds_methods(other_code, is_renamed):
    program = f"""\
        import unittest


        class OrderTest(unittest.TestCase):
            def helper(self):
                return 1

            def test_helper(self):
                assert self.helper() == 1


        {other_code}
        """
    assert rename_succeeds(program, Position(5, 9), "assistant") == is_renamed
