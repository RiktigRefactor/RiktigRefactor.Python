import sys
import textwrap

import pytest

from riktigrefactor.module_import_effects import why_first_import_may_have_effects
from riktigrefactor.workspace import Workspace


def first_import_has_effects(**modules: str) -> bool:
    texts = {f"{name}.py": textwrap.dedent(text) for name, text in modules.items()}
    workspace = Workspace.from_texts("/project", {"main.py": "import lib\n", **texts})
    return (
        why_first_import_may_have_effects(workspace, "lib", workspace.file("main.py"))
        is not None
    )


@pytest.mark.parametrize(
    "lib",
    [
        '"""Docstring."""\nimport json\nfrom json import dumps\n',
        "LIMIT = -1\nNAMES = [1, 2.5, {'a': (3, None)}, {4}]\nALIAS = NAMES\n",
        "def f(x: int | None = None, *args: tuple[int, ...], **kwargs: dict[str, list[int]]) -> 'Later':\n    pass\n",
        "from __future__ import annotations\n\ndef f(x: Later) -> Later:\n    pass\n",
        pytest.param(
            "class Base:\n    size: int = 0\n\n    def area(self) -> int:\n        return 0\n\nclass Square(Base):\n    pass\n",
            marks=pytest.mark.skipif(
                sys.version_info < (3, 6), reason="new in Python 3.6"
            ),
        ),
        "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    import missing\n",
        "import typing\n\nif typing.TYPE_CHECKING:\n    import missing\nelse:\n    LIMIT = 1\n",
        "import other\nfrom other import VALUE\n",
    ],
)
def test_a_module_that_only_defines_has_no_import_effects(lib: str) -> None:
    assert not first_import_has_effects(lib=lib, other="VALUE = 1\n")


@pytest.mark.parametrize(
    "lib",
    [
        "print('loading')\n",
        "LIMIT = compute()\n",
        "def f(x: Later):\n    pass\n\nclass Later:\n    pass\n",
        "import functools\n\n@functools.cache\ndef f():\n    pass\n",
        "from json import JSONDecoder\n\nclass Decoder(JSONDecoder):\n    pass\n",
        "class Base:\n    def __init_subclass__(cls):\n        print(cls)\n\nclass Square(Base):\n    pass\n",
        "import other\n",
        "from json import missing\n",
        "from other import missing\n",
        "from os import sep\n",
        "import collections.abc\n",
        "import main\n",
        "class Base:\n    __init_subclass__ = None\n",
        "class Price:\n    def __slots__(self):\n        pass\n",
        "class Price:\n    '''A price.'''\n    __slots__ = ['__doc__']\n",
        "class Price:\n    __slots__ = ('__dict__', '__dict__')\n",
        "class Base:\n    pass\n\nclass Price(Base):\n    __slots__ = ('__weakref__',)\n",
        "class Price:\n    __slots__ = NAMES\n",
        "__annotations__ = 5\n",
        "import other as __builtins__\n",
        "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    pass\nelse:\n    print('loading')\n",
    ],
)
def test_a_module_that_may_do_something_has_import_effects(lib: str) -> None:
    assert first_import_has_effects(lib=lib, other="print('loading')\n")


def test_a_module_that_imports_itself_through_another_has_import_effects() -> None:
    assert first_import_has_effects(
        lib="import other\n", other="from lib import VALUE\n"
    )


@pytest.mark.parametrize(
    "code_that_sets_it",
    [
        "import typing\n\ntyping.TYPE_CHECKING = True\n",
        "from unittest import mock\n\nmock.patch('typing.TYPE_CHECKING', True).start()\n",
        "from unittest import mock\n\nmock.patch.multiple('typing', TYPE_CHECKING=True).start()\n",
    ],
)
def test_type_checking_set_anywhere_gives_import_effects(
    code_that_sets_it: str,
) -> None:
    lib = (
        "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    print('loading')\n"
    )
    assert first_import_has_effects(lib=lib, other=code_that_sets_it)


def test_a_package_that_may_do_something_gives_its_modules_import_effects() -> None:
    workspace = Workspace.from_texts(
        "/project",
        {
            "main.py": "import pkg.lib\n",
            "pkg/__init__.py": "print('loading')\n",
            "pkg/lib.py": "LIMIT = 1\n",
        },
    )
    assert (
        why_first_import_may_have_effects(
            workspace, "pkg.lib", workspace.file("main.py")
        )
        is not None
    )
