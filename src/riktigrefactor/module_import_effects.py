"""Which imports can be left out without anyone noticing: modules whose first import does nothing observable."""

import ast
import sys

from riktigrefactor.workspace import SourceFile, Workspace

STANDARD_MODULES_WITHOUT_IMPORT_EFFECTS = frozenset(
    """
    abc argparse ast bisect collections collections.abc contextlib copy dataclasses datetime decimal enum fractions
    functools heapq importlib importlib.resources io itertools json keyword math operator os os.path pathlib random re
    shutil statistics string subprocess symtable sys textwrap time tokenize types typing warnings
    """.split()
)
PLATFORM_DEPENDENT_MODULES = frozenset({"os", "os.path", "sys", "time", "subprocess", "shutil", "signal"})


def module_imported_from(file: SourceFile, statement: ast.ImportFrom) -> str:
    if statement.level == 0:
        return statement.module or ""
    base = file.containing_package_name
    for _ in range(statement.level - 1):
        base = base.rpartition(".")[0]
    return ".".join(part for part in (base, statement.module) if part)


def is_standard_module_without_effects(workspace: Workspace, module: str) -> bool:
    top = module.partition(".")[0]
    is_shadowed = any(
        path == f"{top}.py" or path.endswith(f"/{top}.py") or path.endswith(f"{top}/__init__.py") for path in workspace.files
    )
    return module in STANDARD_MODULES_WITHOUT_IMPORT_EFFECTS and top in sys.stdlib_module_names and not is_shadowed


def is_always_defined_by(module_file: SourceFile, name: str) -> bool:
    """True when a statement directly in the module binds the name, and nothing deletes it."""
    if any(isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Del) for node in ast.walk(module_file.tree)):
        return False
    for statement in module_file.tree.body:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and statement.name == name:
            return True
        if isinstance(statement, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in statement.targets
        ):
            return True
        if isinstance(statement, (ast.Import, ast.ImportFrom)) and any(
            (alias.asname or alias.name) == name for alias in statement.names
        ):
            return True
    return False


def names_the_file_may_be_imported_as(file: SourceFile) -> set[str]:
    """Its module name, and each shorter name it has when a directory above it is an import root, as pytest makes
    the directory of a test file: tests/helpers.py may be imported as `helpers` as well as `tests.helpers`."""
    parts = file.path[: -len(".py")].split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    names = set()
    for start in range(len(parts) - 1, -1, -1):
        if not parts[start].isidentifier():
            break
        names.add(".".join(parts[start:]))
    return names
