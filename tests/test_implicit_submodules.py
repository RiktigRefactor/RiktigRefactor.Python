from __future__ import annotations

import importlib.util
import subprocess
import sys

import pytest

from riktigrefactor.implicit_submodules import (
    SUBMODULES_LOADED_IN_OTHER_PACKAGES,
    submodule_that_the_program_may_miss,
)
from riktigrefactor.module_import_effects import (
    STANDARD_MODULES_WITHOUT_IMPORT_EFFECTS,
)
from riktigrefactor.workspace import Workspace


def submodules_loaded_by(module: str) -> set[str]:
    code = f"import sys, {module}; print(*[m for m in sys.modules if '.' in m])"
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", code],
        stdout=subprocess.PIPE,
        check=True,
        text=True,
    )
    return set(result.stdout.split())


def test_the_table_has_every_submodule_that_this_python_loads() -> None:
    loaded_by_package: dict[str, set[str]] = {}
    missing = {}
    for module in sorted(STANDARD_MODULES_WITHOUT_IMPORT_EFFECTS):
        if importlib.util.find_spec(module) is None:
            continue  # new in a later version of Python
        own = {module, *(f"{module.partition('.')[0]}.path",)}
        found = set()
        for submodule in submodules_loaded_by(module) - own:
            package = submodule.rpartition(".")[0]
            if package not in loaded_by_package:
                loaded_by_package[package] = submodules_loaded_by(package)
            if submodule not in loaded_by_package[package]:
                found.add(submodule)
        found -= SUBMODULES_LOADED_IN_OTHER_PACKAGES.get(module, frozenset())
        if found:
            missing[module] = found

    assert missing == {}


@pytest.mark.parametrize(
    ("module", "text"),
    [
        ("typing", "import collections\ncollections.abc.Mapping\n"),
        ("typing", "import collections as c\nc.abc.Mapping\n"),
        ("pathlib", "import urllib\nurllib.parse.quote('a')\n"),
        ("dataclasses", "import importlib\ngetattr(importlib, 'machinery')\n"),
        ("shutil", "import compression\nm = compression\nm.zstd.compress(b'a')\n"),
        ("typing", "import collections\ncollections.abc.Mapping\nimport collections.abc\n"),
    ],
)  # fmt: skip
def test_a_submodule_that_nothing_else_imports_may_be_missed(module, text) -> None:
    workspace = Workspace.from_texts("/project", {"main.py": text})

    assert submodule_that_the_program_may_miss(workspace, module) is not None


@pytest.mark.parametrize(
    ("module", "text"),
    [
        ("typing", "import collections.abc\ncollections.abc.Mapping\n"),
        ("typing", "from collections import abc\nabc.Mapping\n"),
        ("pathlib", "import argparse\nargparse.ArgumentParser().parse('a')\n"),
        ("pathlib", "from urllib.parse import quote\n"),
        ("os", "import collections\ncollections.abc.Mapping\n"),
    ],
)
def test_other_reads_do_not_need_the_import(module, text) -> None:
    workspace = Workspace.from_texts("/project", {"main.py": text})

    assert submodule_that_the_program_may_miss(workspace, module) is None
