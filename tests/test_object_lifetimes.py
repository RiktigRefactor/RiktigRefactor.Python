import importlib
import io
import types

from riktigrefactor.object_lifetimes import (
    _CALLEES_GIVING_WHAT_HOLDS_NOTHING,
    _CALLEES_WITH_A_PLAIN_RESULT,
    is_class_whose_objects_do_something_when_freed,
)
from riktigrefactor.semantics import Symbol, SymbolKind


def classes_with_a_finalizer_among(paths: set[str]) -> dict[str, type]:
    """The classes with `__del__` that the paths name, or that the modules they name hold, in the running Python."""
    found = {}
    for path in paths:
        module_name, _, rest = path.partition(".")
        names = rest.split(".") if rest else []
        module = importlib.import_module(module_name)
        while names and isinstance(getattr(module, names[0], None), types.ModuleType):
            module = getattr(module, names.pop(0))
        value = module
        for name in names:
            value = getattr(value, name)
        members = vars(value).items() if isinstance(value, types.ModuleType) else [("", value)]
        for name, member in members:
            if isinstance(member, type) and any("__del__" in vars(kind) for kind in member.__mro__ if kind is not object):
                found[f"{value.__name__ if isinstance(value, types.ModuleType) else path}.{name}".rstrip(".")] = member
    return found


def test_classes_of_python_with_a_finalizer_count_unless_it_only_frees_memory() -> None:
    found = classes_with_a_finalizer_among(_CALLEES_WITH_A_PLAIN_RESULT | _CALLEES_GIVING_WHAT_HOLDS_NOTHING)
    harmless = {path for path, kind in found.items() if kind in (io.BytesIO, io.StringIO)}
    for path in set(found) - harmless:
        module, _, name = path.partition(".")
        assert is_class_whose_objects_do_something_when_freed(Symbol(SymbolKind.EXTERNAL, module, (), name)), path
    for path in harmless:
        module, _, name = path.partition(".")
        assert not is_class_whose_objects_do_something_when_freed(Symbol(SymbolKind.EXTERNAL, module, (), name)), path
    assert {"io.BytesIO", "io.StringIO", "tokenize.TextIOWrapper"} <= set(found)
