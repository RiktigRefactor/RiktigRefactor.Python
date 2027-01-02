"""Which words count as used by code, so that prose about a function is not taken for a use of it."""

import sys

import pytest

from riktigrefactor.spelled_names import words_of_code
from riktigrefactor.workspace import Workspace


def code_uses_the_path(code):
    workspace = Workspace.from_texts("/project", {"main.py": code})
    return "__path__" in words_of_code(workspace)


@pytest.mark.parametrize(
    "code",
    [
        "# changes __path__\n",
        '"""Changes __path__."""\n',
        'def f():\n    """Changes __path__."""\n',
        'x = 1\n"""Changes __path__."""\n',
        "__path__s = []\n",
    ],
)
def test_prose_and_longer_names_are_no_use(code):
    assert not code_uses_the_path(code)


@pytest.mark.parametrize(
    "code",
    [
        "__path__ = []\n",
        "import shop\nshop.__path__.append('plugins')\n",
        "from shop import __path__ as places\n",
        "import shop.__path__.places\n",
        "def f():\n    global __path__\n",
        "f(__path__=[])\n",
        "def f(__path__): pass\n",
        "getattr(shop, '__path__')\n",
        "getattr(shop, '__pa\\x74h__')\n",
        "shop.__ｐath__\n",
        "exec('shop.__path__.clear()')\n",
        "exec(b'shop.__path__.clear()')\n",
        pytest.param(
            "exec(f'{name}.__path__.clear()')\n",
            marks=pytest.mark.skipif(
                sys.version_info < (3, 6), reason="new in Python 3.6"
            ),
        ),
        '"""\n>>> shop.__path__.clear()\n"""\n',
    ],
)
def test_every_way_to_name_it_in_code_is_a_use(code):
    assert code_uses_the_path(code)


def test_a_script_without_a_suffix_is_code():
    workspace = Workspace("/project", [], scripts={"tool": "shop.__path__.clear()"})
    assert "__path__" in words_of_code(workspace)
