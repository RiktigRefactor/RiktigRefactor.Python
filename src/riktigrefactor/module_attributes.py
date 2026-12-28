"""Which attributes of a module object reach its namespace, derived from the running Python.

`lib.__getattribute__("f")`, `lib.__setattr__("f", g)` and `lib.__dict__` read or change a global of `lib` by its
spelling, as `getattr(lib, "f")` does. Each attribute of a module object is tried on a fresh module: it reaches the
namespace when it is the namespace, or when calling it with a name reads, lists or changes a global. Python also calls
the module's own `__getattr__` and `__dir__` with names or for listings (PEP 562), which a fresh module that defines
them shows. The other attributes of a module, of `types.ModuleType` and of `object` are plain.
"""

from __future__ import annotations

import functools
import types

_PROBE_GLOBAL = "probe_global_name"
_ATTRIBUTES_A_MODULE_MAY_HAVE = (
    "__file__",
    "__path__",
    "__cached__",
    "__builtins__",
    "__all__",
)


def _fresh_module() -> types.ModuleType:
    module = types.ModuleType("probe")
    setattr(module, _PROBE_GLOBAL, 1)
    return module


def _reaches_the_namespace(name: str) -> bool:
    module = _fresh_module()
    value = getattr(module, name, None)
    if value is module.__dict__:
        return True
    if not callable(value) or isinstance(value, type):
        return False
    for arguments in [(), (_PROBE_GLOBAL,), (_PROBE_GLOBAL, 2), (2,)]:
        module = _fresh_module()
        before = dict(module.__dict__)
        try:
            result = getattr(module, name)(*arguments)
        except Exception:
            continue
        lists_it = isinstance(
            result, (list, tuple, set, frozenset, dict)
        ) and _PROBE_GLOBAL in str(result)
        if (
            dict(module.__dict__) != before
            or result is module.__dict__
            or result == 1
            or lists_it
        ):
            return True
    return False


def _functions_python_calls_on_a_module() -> set[str]:
    module = _fresh_module()
    called: set[str] = set()

    def recorder(name: str) -> object:
        def record(*arguments: object) -> list[str]:
            called.add(name)
            if name == "__getattr__":
                raise AttributeError(arguments[0] if arguments else "")
            return []

        return record

    for name in (
        "__getattr__",
        "__dir__",
        "__getattribute__",
        "__setattr__",
        "__delattr__",
    ):
        setattr(module, name, recorder(name))
    getattr(module, "missing_name", None)
    dir(module)
    return called


@functools.lru_cache(maxsize=None)
def attributes_reaching_the_namespace() -> frozenset[str]:
    names = (
        set(dir(_fresh_module()))
        | set(dir(types.ModuleType))
        | set(_ATTRIBUTES_A_MODULE_MAY_HAVE)
    )
    return frozenset(
        {name for name in names if _reaches_the_namespace(name)}
        | _functions_python_calls_on_a_module()
    )


@functools.lru_cache(maxsize=None)
def plain_attributes() -> frozenset[str]:
    names = (
        set(dir(_fresh_module()))
        | set(dir(types.ModuleType))
        | set(dir(object))
        | set(_ATTRIBUTES_A_MODULE_MAY_HAVE)
    )
    return frozenset(names - attributes_reaching_the_namespace() - {_PROBE_GLOBAL})


def reading_it_lets_the_module_escape(name: str, is_bound_by_the_module: bool) -> bool:
    """Reading `module.name` hands out the module's namespace, unless it is a name the module binds or a plain
    attribute of every module.
    """
    if name in attributes_reaching_the_namespace():
        return True
    return not is_bound_by_the_module and name not in plain_attributes()
