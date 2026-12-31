"""Every module of the standard library that asks which module calls it is listed in callers_module.py."""

from __future__ import annotations

import sys
import sysconfig
from pathlib import Path

import pytest

from riktigrefactor.callers_module import (
    FUNCTIONS_THAT_ASK_WHICH_MODULE_CALLS,
    MODULES_THAT_ASK,
)

_NOT_A_LIBRARY = {"test", "idlelib", "site-packages", "__pycache__", "__phello__"}


def _modules_that_ask() -> set[str]:
    library = Path(sysconfig.get_paths()["stdlib"])
    found = set()
    for path in library.rglob("*.py"):
        parts = path.relative_to(library).with_suffix("").parts
        if _NOT_A_LIBRARY.intersection(parts):
            continue
        if "_getframemodulename" in path.read_text(encoding="utf-8", errors="replace"):
            found.add(".".join(part for part in parts if part != "__init__"))
    return found


@pytest.mark.skipif(
    sys.version_info < (3, 12), reason="sys._getframemodulename is new in Python 3.12"
)
def test_every_module_that_asks_which_module_calls_it_is_listed() -> None:
    assert _modules_that_ask() <= MODULES_THAT_ASK


def test_each_listed_module_has_a_function_in_the_list() -> None:
    modules = {
        path.rpartition(".")[0] for path in FUNCTIONS_THAT_ASK_WHICH_MODULE_CALLS.paths
    }
    assert modules >= MODULES_THAT_ASK
