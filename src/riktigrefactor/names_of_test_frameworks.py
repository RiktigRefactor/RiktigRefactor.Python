"""Names that unittest and pytest look up by spelling: they run, or pass a value to, whatever has such a name."""

import ast

from riktigrefactor.workspace import SourceFile, Workspace

_MODULE_NAMES = frozenset(
    """
    load_tests setUpModule tearDownModule setup_module teardown_module setup_function teardown_function
    collect_ignore collect_ignore_glob
    """.split()
)
_METHOD_NAMES = frozenset("setup_class teardown_class setup_method teardown_method setup teardown".split())


def module_name_role(name: str) -> str | None:
    """What a module-level definition does because of its name alone."""
    if name in _MODULE_NAMES or name.startswith("pytest"):
        return f"as {name}"
    if name.startswith("test"):
        return "as a test"
    return "as a test class" if name.startswith("Test") else None


def is_found_in_a_class(name: str) -> bool:
    return name.startswith("test") or name in _METHOD_NAMES


def uses_a_test_framework(workspace: Workspace) -> bool:
    for file in workspace.files.values():
        if _is_test_file(file):
            return True
        for node in ast.walk(file.tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            if any(name.partition(".")[0] in ("pytest", "unittest", "_pytest") for name in names):
                return True
    return False


def _is_test_file(file: SourceFile) -> bool:
    name = file.path.rpartition("/")[2]
    return name == "conftest.py" or name.startswith("test_") or name.endswith("_test.py")


def is_fixture(function: ast.AST) -> bool:
    """`@pytest.fixture`: tests and other fixtures ask for it with a parameter of the same name."""
    for decorator in getattr(function, "decorator_list", []):
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        name = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")
        if name.endswith("fixture"):
            return True
    return False


def gets_arguments_by_name(function: ast.AST) -> bool:
    """A test, a fixture, or a hook, which pytest calls with the arguments that its parameters name."""
    return is_fixture(function) or getattr(function, "name", "").startswith(("test", "pytest_"))
