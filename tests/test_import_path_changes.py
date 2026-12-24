import importlib._bootstrap
import importlib._bootstrap_external
import inspect
import re
import site
import sys

from riktigrefactor.import_path_changes import (
    FUNCTIONS_OF_SITE_THAT_ONLY_READ,
    LISTS_OF_THE_IMPORT_SYSTEM,
)


def test_the_lists_are_those_that_the_import_system_reads() -> None:
    source = inspect.getsource(importlib._bootstrap) + inspect.getsource(
        importlib._bootstrap_external
    )
    read = {
        f"sys.{name}"
        for name in re.findall(r"\bsys\.(\w+)", source)
        if isinstance(getattr(sys, name, None), (list, dict))
    }

    assert read - {"sys.modules"} == LISTS_OF_THE_IMPORT_SYSTEM


def test_the_functions_of_site_that_only_read_exist() -> None:
    new_in_python_3_13 = {"gethistoryfile"}
    missing = {
        name
        for name in FUNCTIONS_OF_SITE_THAT_ONLY_READ
        if not inspect.isfunction(getattr(site, name, None))
    }
    assert missing <= (new_in_python_3_13 if sys.version_info < (3, 13) else set())
