"""Code that lists the files of a directory or the modules of a package, and so finds a file that a refactoring adds.

A plugin loader that imports every module of its package runs the new module too, and expects of it what it expects of the
others. The list holds what the standard library has for listing; a path that the program gives to another package is not
followed.
"""

from __future__ import annotations

import ast

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.protocol import RefusalCodes, RefusalError
from riktigrefactor.semantics import attribute_names_spelled_by
from riktigrefactor.uses_of_paths import SuspectPaths

_FUNCTIONS_THAT_LIST = SuspectPaths(
    "*.glob",
    "*.iterdir",
    "*.rglob",
    "*.walk",
    "*.discover",
    "compileall.compile_dir",
    "compileall.compile_path",
    "glob.glob",
    "glob.iglob",
    "importlib.resources.contents",
    "importlib.resources.files",
    "os.fwalk",
    "os.listdir",
    "os.scandir",
    "os.walk",
    "pkgutil.iter_modules",
    "pkgutil.walk_packages",
    "unittest.TestLoader",
    "unittest.defaultTestLoader",
    "unittest.main",
    "unittest.TestProgram",
)
_ATTRIBUTES_OF_PACKAGES_THAT_LIST = {"__path__", "submodule_search_locations"}


def check_nothing_lists_files(context: AnalyzedWorkspace, new_path: str) -> None:
    """Refuses to add a file where the workspace has code that lists files or modules; which directory it lists is not
    worked out.
    """
    for use in context.bindings.meanings.uses_of(_FUNCTIONS_THAT_LIST):
        raise RefusalError(
            RefusalCodes.RUNTIME_PROTOCOL_NAME,
            f"{use.description.rstrip(',')} lists files or modules, and could find the new file {new_path}.",
            use.location,
        )
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if _ATTRIBUTES_OF_PACKAGES_THAT_LIST.intersection(
                attribute_names_spelled_by(node)
            ):
                raise RefusalError(
                    RefusalCodes.RUNTIME_PROTOCOL_NAME,
                    f"This reads where a package finds its modules, and could find the new file {new_path}.",
                    file.location_of_node(node),
                )
