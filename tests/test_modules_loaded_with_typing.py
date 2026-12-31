from __future__ import annotations

import importlib.util
import subprocess
import sys

import pytest

from riktigrefactor.modules_loaded_with_typing import MODULES_LOADED_BY

_PRINT_WHAT_IT_LOADS = """
import sys
before = set(sys.modules)
import {module}
print(*sorted({{name.partition(".")[0] for name in set(sys.modules) - before}}))
"""


def modules_loaded_by(module: str, *options: str) -> set[str]:
    code = _PRINT_WHAT_IT_LOADS.format(module=module)
    result = subprocess.run(
        [sys.executable, *options, "-c", code],
        stdout=subprocess.PIPE,
        check=True,
        text=True,
    )
    return set(result.stdout.split())


@pytest.mark.parametrize("module", sorted(MODULES_LOADED_BY))
@pytest.mark.parametrize("options", [("-I",), ("-I", "-S")], ids=" ".join)
def test_the_table_has_every_module_that_this_python_loads(
    module: str, options: tuple[str, ...]
) -> None:
    if importlib.util.find_spec(module) is None:
        pytest.skip(f"{module} is not installed")
    if "-S" in options and module != "typing":
        pytest.skip(f"without site, {module} is not found")

    assert modules_loaded_by(module, *options) - MODULES_LOADED_BY[module] == set()
