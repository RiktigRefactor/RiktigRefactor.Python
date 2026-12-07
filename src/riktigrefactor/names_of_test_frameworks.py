"""Names that unittest and pytest look up by spelling: they run, or pass a value to, whatever has such a name.

Any file can be a test file: pytest collects a file that its configuration names (`python_files`), or that the command
line gives, whatever its name. So these names count in every workspace.
"""

import ast
from collections.abc import Callable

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


def may_be_fixture(function: ast.AST, is_proven_not_a_fixture: Callable[[ast.expr], bool]) -> bool:
    """`@pytest.fixture`, however it is spelled (`fx = pytest.fixture`, a wrapper, a plugin's own `fixture`):
    tests and other fixtures ask for it with a parameter of the same name. Any decorator counts, unless it is proven
    not to be one."""
    return any(not is_proven_not_a_fixture(decorator) for decorator in getattr(function, "decorator_list", []))


def gets_arguments_by_name(function: ast.AST, is_proven_not_a_fixture: Callable[[ast.expr], bool]) -> bool:
    """A test, a possible fixture, or a hook, which pytest calls with the arguments that its parameters name."""
    return may_be_fixture(function, is_proven_not_a_fixture) or getattr(function, "name", "").startswith(("test", "pytest_"))
