"""Names that unittest looks up by spelling: it runs whatever has such a name."""

_MODULE_NAMES = frozenset("load_tests setUpModule tearDownModule".split())


def module_name_role(name: str) -> str | None:
    """What a module-level definition does because of its name alone."""
    return f"as {name}" if name in _MODULE_NAMES else None


def is_found_in_a_class(name: str) -> bool:
    return name.startswith("test")
