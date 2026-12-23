"""Prints, as JSON, what of the standard library can give a frame, a traceback, the cells of a closure, or the locals or
globals of a frame, by their names: the attributes of the objects that ordinary code has (exceptions, functions,
generators, coroutines, frames, and tracebacks), and the functions and classes of the modules that deal with frames.

It calls those functions with frames, tracebacks, functions and the like, so tests run it in a process of its own.
"""

from __future__ import annotations

import asyncio
import contextlib
import gc
import itertools
import json
import sys
import types
import warnings
from collections.abc import Callable, Iterator, Mapping

_MODULES = ["gc", "inspect", "sys", "threading", "traceback", "types", "warnings"]
_PREFIXES_OF_FUNCTIONS_NOT_CALLED = (
    "_clear", "_enable", "activate", "add", "breakpoint", "call_tracing", "deactivate", "del", "dump", "enable", "exit",
    "interrupt", "register", "remote", "set", "_set", "shutdown", "start", "unregister", "excepthook", "unraisablehook", "displayhook",
    "_exit", "cancel", "disable", "freeze", "unfreeze", "_dump",
)  # fmt: skip
"""Functions that change the process, which are not called; those that set a function that Python calls with frames are
called with one that records what it gets."""
_PROBE_GLOBAL = object()
_PROBE_CELL = object()


def _cell() -> object:
    held = 1
    return (lambda: held).__closure__[0]


_CELL_TYPE = type(_cell())
_NAMES = {"_probe_local": "locals", "_probe_cell": "locals", "_PROBE_GLOBAL": "globals"}


def _reached(value: object, depth: int = 0, seen: set[int] | None = None) -> str | None:
    """ "locals" when the value is or holds a frame, a traceback, a cell, or a mapping with the name of a local;
    "globals" when it holds one with the name of a global only."""
    seen = set() if seen is None else seen
    if (
        id(value) in seen
        or depth > 3
        or len(seen) > 5000
        or isinstance(value, (str, bytes, int, float, type, types.ModuleType))
    ):
        return None
    seen.add(id(value))
    if isinstance(value, (types.FrameType, types.TracebackType)):
        return "locals"
    if isinstance(value, _CELL_TYPE):
        with contextlib.suppress(ValueError):  # an empty cell
            return "locals" if value.cell_contents is _PROBE_CELL else None
        return None
    parts: list[object] = []
    if isinstance(value, Mapping):
        names = {_NAMES[key] for key in value if isinstance(key, str) and key in _NAMES}
        if names:
            return "locals" if "locals" in names else "globals"
        parts = list(itertools.islice(value.values(), 200))
    elif isinstance(value, (list, tuple, set, frozenset)):
        parts = list(itertools.islice(value, 200))
    elif isinstance(value, types.GeneratorType):
        with contextlib.suppress(Exception):
            parts = list(itertools.islice(value, 20))
    if type(value).__module__.lstrip("_") in _MODULES and not callable(value):
        parts += list(itertools.islice(getattr(value, "__dict__", {}).values(), 200))
        slots = [
            slot
            for kind in type(value).__mro__
            for slot in getattr(kind, "__slots__", ())
            if isinstance(slot, str)
        ]
        parts += [getattr(value, slot, None) for slot in slots]
    found = {_reached(part, depth + 1, seen) for part in parts} - {None}
    return "locals" if "locals" in found else next(iter(found), None)


def _asynchronous_generators() -> list[object]:
    if sys.version_info < (3, 6):
        return []
    # Python 3.5 cannot parse it.
    exec("async def _generator(_probe_local):\n    yield _probe_local", globals())
    return [globals()["_generator"](41)]


def _probe(function: Callable[..., object]) -> str | None:
    """What the function gives when it is called with what ordinary code has: no frame or traceback."""
    _probe_local = 41
    _probe_cell = _PROBE_CELL

    def inner() -> int:
        return _probe_cell + len(str(_PROBE_GLOBAL))

    def generator() -> Iterator[int]:
        yield _probe_local

    try:
        raise ValueError(_probe_local)
    except ValueError as caught:
        error = caught

    async def coroutine() -> int:
        return _probe_local

    started = generator()
    next(started)
    waiting = coroutine()
    found = set()
    for arguments in [
        (),
        (error,),
        (inner,),
        (started,),
        (waiting,),
        *((generator,) for generator in _asynchronous_generators()),
        (0,),
        (1,),
        (None,),
    ]:
        for keywords in ({}, {"capture_locals": True}):
            for is_handling in (False, True):
                try:
                    with warnings.catch_warnings(), contextlib.redirect_stderr(
                        None
                    ), contextlib.redirect_stdout(None):
                        warnings.simplefilter("ignore")
                        result = (
                            _call_while_handling(error, function, arguments, keywords)
                            if is_handling
                            else function(*arguments, **keywords)
                        )
                except BaseException:
                    continue
                found.add(_reached(result))
    waiting.close()
    found.discard(None)
    return "locals" if "locals" in found else next(iter(found), None)


def _call_while_handling(
    error: BaseException,
    function: Callable[..., object],
    arguments: tuple,
    keywords: dict,
) -> object:
    """Called in an except clause, where `sys.exc_info()` and the like give the exception that is handled."""
    try:
        raise error
    except type(error):
        return function(*arguments, **keywords)


def _probe_setter(setter: Callable[[object], object]) -> str | None:
    """A function such as `sys.settrace` that makes Python call the function it is given, with a frame."""
    got: list[object] = []

    def record(*arguments: object) -> object:
        got.extend(arguments)
        return record

    try:
        setter(record)
        _probe(lambda: None)
    except BaseException:
        return None
    finally:
        with contextlib.suppress(BaseException):
            setter(None)
    return _reached(got)


def _members(module_name: str) -> Iterator[tuple[str, object]]:
    module = __import__(module_name)
    for name, member in list(vars(module).items()):
        if name.startswith("__") or not callable(member):
            continue
        yield f"{module_name}.{name}", member
        if isinstance(member, type):
            for attribute, value in list(vars(member).items()):
                if isinstance(value, (classmethod, staticmethod)):
                    yield (
                        f"{module_name}.{name}.{attribute}",
                        getattr(member, attribute),
                    )


def functions() -> dict[str, str]:
    found = {}
    for module_name in _MODULES:
        for path, member in _members(module_name):
            name = path.rpartition(".")[2]
            if name.lstrip("_").startswith(("settrace", "setprofile")) or name in (
                "settrace",
                "setprofile",
            ):
                reached = _probe_setter(member)
            elif name.lstrip("_").startswith(_PREFIXES_OF_FUNCTIONS_NOT_CALLED):
                continue
            else:
                reached = _probe(member)
            if reached is not None:
                found[path] = reached
    return found


def attributes() -> dict[str, str]:
    _probe_local = 41
    _probe_cell = _PROBE_CELL

    def inner() -> int:
        return _probe_cell + len(str(_PROBE_GLOBAL))

    def generator() -> Iterator[int]:
        yield _probe_local

    async def coroutine() -> int:
        await asyncio.sleep(0)
        return _probe_local

    def fail() -> None:
        raise ValueError(_probe_local)

    try:
        fail()
    except ValueError as caught:
        error = caught
    objects = [
        sys._getframe(),
        error.__traceback__,
        error,
        inner,
        generator(),
        coroutine(),
        *_asynchronous_generators(),
        inner.__code__,
    ]
    found = {}
    for value in objects:
        for name in dir(value):
            with contextlib.suppress(Exception):
                reached = _reached_directly(getattr(value, name))
                if reached is not None:
                    found[name] = reached
    for value in objects:
        if isinstance(value, types.CoroutineType):
            value.close()
    return found


def _reached_directly(value: object) -> str | None:
    if isinstance(value, (types.FrameType, types.TracebackType)):
        return "locals"
    if (
        isinstance(value, tuple)
        and value
        and all(isinstance(item, _CELL_TYPE) for item in value)
    ):
        return "locals"
    if isinstance(value, Mapping):
        names = {_NAMES[key] for key in value if isinstance(key, str) and key in _NAMES}
        return "locals" if "locals" in names else next(iter(names), None)
    return None


if __name__ == "__main__":
    gc.disable()
    print(
        json.dumps(
            {"attributes": attributes(), "functions": functions()},
            indent=1,
            sort_keys=True,
        )
    )
