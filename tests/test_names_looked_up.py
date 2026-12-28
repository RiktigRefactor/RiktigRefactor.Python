"""The tables in names_looked_up.py hold everything that the running Python looks up by name on an object that it gets.

A new version of Python that looks up more makes these tests fail. Run them with RIKTIG_WRITE_EXPECTED=1 to add it to the
tables, and read the difference: a name that is looked up can no longer be renamed or moved on an object that the call gets.
"""

from __future__ import annotations

import asyncio
import builtins
import collections
import collections.abc
import contextlib
import functools
import importlib
import io
import json
import logging
import os
import queue
import re
import subprocess
import sys
import typing
import unittest
import unittest.mock
import weakref
from collections.abc import Callable, Coroutine, Iterator
from pathlib import Path

import pytest
from derived_lookups import (
    ANY_NAME,
    BUILTIN_TYPES,
    Recorder,
    is_special,
    looked_up_by_methods_of,
    looked_up_by_source,
    looked_up_when_run,
    record,
    record_result,
)

from riktigrefactor import names_looked_up
from riktigrefactor.names_looked_up import (
    NAMES_A_MAPPING_PATTERN_LOOKS_UP,
    NAMES_CHECKED_BY_TYPES,
    NAMES_LOOKED_UP_BY_CALLS,
    NAMES_LOOKED_UP_BY_METHODS,
    NAMES_THE_LANGUAGE_LOOKS_UP,
)
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES

pytestmark = pytest.mark.filterwarnings("ignore")

_READ_AND_RUN = {
    "bisect", "contextlib", "copy", "decimal.Decimal", "dataclasses.field", "dataclasses.replace", "dataclasses.asdict",
    "dataclasses.astuple", "dataclasses.fields", "functools.partial", "functools.partialmethod", "functools.reduce",
    "functools.cmp_to_key", "functools.update_wrapper", "functools.wraps", "functools.total_ordering", "hashlib", "heapq",
    "itertools", "json.dump", "json.dumps", "math", "os.path", "pprint", "queue", "random.choice", "random.choices",
    "random.sample", "random.shuffle", "reprlib.repr", "sys.getrefcount", "sys.getsizeof", "types", "base64", "binascii",
}  # fmt: skip
_ONLY_RUN = {
    "abc", "collections", "datetime", "enum", "functools", "glob", "json", "pathlib", "re", "string", "struct", "textwrap",
    "time", "typing", "uuid", "weakref", "os.fspath", "os.fsdecode", "os.fsencode", "dataclasses", "pytest.approx", "pytest.param",
    "pytest.raises",
}  # fmt: skip
"""Their source handles many other objects by the same names, so what it looks up on the one that it gets cannot be read off."""

_CLASSES_OF_CONTAINERS = [
    list, dict, set, collections.deque, collections.Counter, collections.OrderedDict,
    collections.ChainMap, collections.UserDict, collections.UserList, queue.Queue,
    *([queue.SimpleQueue] if sys.version_info >= (3, 7) else []), asyncio.Queue, weakref.WeakValueDictionary, weakref.WeakKeyDictionary, weakref.WeakSet,
]  # fmt: skip


def _public_callables(path: str) -> Iterator[tuple[str, str]]:
    module_name, _, name = path.rpartition(".")
    try:
        module = importlib.import_module(path)
    except ImportError:
        if module_name:  # Python 3.6 has no module dataclasses
            yield module_name, name
        return
    public = getattr(module, "__all__", None) or [
        n for n in dir(module) if not n.startswith("_")
    ]
    trusted = {  # ntpath.__all__ of Python 3.12 lacks isdevdrive
        known.rpartition(".")[2]
        for known in NAMES_LOOKED_UP_BY_CALLS
        if known.rpartition(".")[0] == path
    }
    for name in sorted({*public, *trusted}):
        if callable(getattr(module, name, None)) and not isinstance(
            getattr(module, name), typing.TypeVar
        ):
            yield path, name


@pytest.fixture(autouse=True)
def nothing_left_behind() -> Iterator[None]:
    logger = logging.getLogger()
    handler = logging.StreamHandler(io.StringIO())
    raise_exceptions, logging.raiseExceptions = logging.raiseExceptions, False
    registry = dict(weakref.finalize._registry)
    logger.addHandler(handler)
    yield
    logger.removeHandler(handler)
    logging.raiseExceptions = raise_exceptions
    weakref.finalize._registry.clear()
    weakref.finalize._registry.update(registry)


def _derived_by_calls() -> dict[str, set[str]]:
    derived: dict[str, set[str]] = {}
    for entry in sorted(_ONLY_RUN | _READ_AND_RUN):
        for module_name, name in _public_callables(entry):
            path = f"{module_name}.{name}"
            names = set(looked_up_when_run(path))
            if entry in _READ_AND_RUN:
                by_source, why_any = looked_up_by_source(module_name, name)
                names |= {ANY_NAME} if why_any else by_source
            derived[path] = derived.get(path, set()) | names
    for name, use in _USES_OF_ASYNCIO.items():
        derived[f"asyncio.{name}"] = record(use) | record_result(use)
    return derived


def _in_a_loop(use: Callable) -> Callable:
    async def run(argument: object) -> None:
        if callable(argument) and not isinstance(argument, Recorder):
            make = argument

            async def returning() -> object:
                return make()

            argument = returning()
        with contextlib.suppress(Exception):
            await use(argument)

    return lambda argument: _run_in_a_loop(run(argument))


def _run_in_a_loop(coroutine: Coroutine) -> None:
    if sys.version_info >= (3, 7):
        asyncio.run(coroutine)
        return
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(coroutine)
    loop.close()


_USES_OF_ASYNCIO = {
    "create_task": _in_a_loop(lambda a: asyncio.create_task(a)),
    "ensure_future": _in_a_loop(lambda a: asyncio.ensure_future(a)),
    "gather": _in_a_loop(lambda a: asyncio.gather(a, asyncio.sleep(0))),
    "shield": _in_a_loop(lambda a: asyncio.shield(a)),
    "wait_for": _in_a_loop(lambda a: asyncio.wait_for(a, 1)),
}


def _derived_by_methods() -> dict[str, set[str]]:
    derived: dict[str, set[str]] = {}

    def add(make: Callable[[], object], name: str) -> None:
        derived.setdefault(name, set()).update(
            record(lambda *a, **k: getattr(make(), name)(*a, **k))
        )

    for kind in _CLASSES_OF_CONTAINERS:
        for name in sorted(
            names_looked_up.METHODS_OF_CONTAINERS & set(dir(kind)) - {"get", "put"}
        ):
            add(kind, name)
    add(lambda: queue.Queue(), "put")
    for name in sorted(names_looked_up.METHODS_LOGGING_AN_ARGUMENT):
        add(lambda: logging.getLogger("derived"), name)
    for name in dir(re.compile("a")):
        if not name.startswith("_"):
            add(lambda: re.compile("a"), name)
    for kind in (unittest.TestCase, unittest.mock.Mock):
        for name in dir(kind):
            if name.startswith(("assert", "subTest")):
                add(kind, name)
    return derived


def _check_table(
    table_name: str, table: dict[str, str], derived: dict[str, set[str]]
) -> None:
    missing = {}
    for path, names in sorted(derived.items()):
        known = (
            names_looked_up.names_of(table, path)
            if table is NAMES_LOOKED_UP_BY_CALLS
            else set(table.get(path, "").split())
        )
        new = names - known - NAMES_THE_LANGUAGE_LOOKS_UP
        if new and ANY_NAME not in known:
            missing[path] = (
                " ".join(sorted(known | names - NAMES_THE_LANGUAGE_LOOKS_UP))
                if ANY_NAME not in names
                else ANY_NAME
            )
    if missing and os.environ.get("RIKTIG_WRITE_EXPECTED"):
        source = Path(names_looked_up.__file__)
        text = source.read_text(encoding="utf-8")
        start = text.index(f"{table_name}: dict[str, str] = {{\n")
        end = text.index("\n}\n", start)
        entries = {**table, **missing}
        lines = [f'    "{path}": "{names}",' for path, names in sorted(entries.items())]
        new_text = f"{table_name}: dict[str, str] = {{\n" + "\n".join(lines)
        source.write_bytes((text[:start] + new_text + text[end:]).encode())
    assert missing == {}, f"{table_name} does not have these"


def test_calls_look_up_only_the_names_in_the_table() -> None:
    _check_table(
        "NAMES_LOOKED_UP_BY_CALLS", NAMES_LOOKED_UP_BY_CALLS, _derived_by_calls()
    )


def test_methods_look_up_only_the_names_in_the_table() -> None:
    _check_table(
        "NAMES_LOOKED_UP_BY_METHODS", NAMES_LOOKED_UP_BY_METHODS, _derived_by_methods()
    )


@pytest.mark.parametrize(
    "class_name, method",
    sorted(names_looked_up.CLASS_METHODS_OF_BUILTINS_THAT_MAKE_A_CONTAINER),
)
def test_class_methods_of_builtins_look_up_only_what_the_language_does(
    class_name: str, method: str
) -> None:
    function = getattr(getattr(builtins, class_name), method)

    assert record(function) <= NAMES_THE_LANGUAGE_LOOKS_UP
    assert record(lambda value: function("a", value)) <= NAMES_THE_LANGUAGE_LOOKS_UP


def test_every_call_that_is_trusted_is_derived() -> None:
    derived = {
        f"{module}.{name}"
        for entry in _ONLY_RUN | _READ_AND_RUN
        for module, name in _public_callables(entry)
    }
    derived |= {f"asyncio.{name}" for name in _USES_OF_ASYNCIO}
    prefixes = {
        ".".join(path.split(".")[:length])
        for path in derived
        for length in range(1, path.count(".") + 2)
    }
    trusted = {p for p in NAMES_LOOKED_UP_BY_CALLS if not _is_missing_here(p)}
    without_a_derivation = {
        p for p in _TRUSTED_WITHOUT_A_DERIVATION if not _is_missing_here(p)
    }
    assert trusted - prefixes == without_a_derivation


def _is_missing_here(path: str) -> bool:
    """Whether this Python has the module but not the function, such as heapq.heappop_max before 3.14."""
    module_name, _, name = path.rpartition(".")
    if module_name.partition(".")[0] not in STANDARD_LIBRARY_MODULES:
        return False
    if module_name == "dataclasses" and sys.version_info < (3, 7):
        return True
    return not hasattr(importlib.import_module(module_name), name)


_TRUSTED_WITHOUT_A_DERIVATION = {
    "asyncio.run",
    "pytest.fixture",
    "pytest.mark",
    "typing_extensions",
}
"""asyncio.run cannot run in another loop, and is used by every check of asyncio. The others are not of the standard library."""


_SYNTAX = [
    "{**x}",
    "dict(**x)",
    "print(1, file=x, flush=True)",
    "[*x]",
    "a, *b = x",
    "f'{x} {x!r} {x:>3}'",
    "x[0], x[1:2]",
    "x[0] = 1",
    "x < 1, x == 1, x in [1], 1 in x",
    "bool(x) and not x",
    "with x: pass",
    "for _ in x: pass",
    "list(g())\ndef unused(): pass",
    "class C(metaclass=lambda *a, **k: None): y = x",
    "try: raise ValueError(x)\nexcept ValueError as e: str(e)",
    "match x:\n    case {'a': 1, **rest}: pass\n    case [1, *_]: pass\n    case int(): pass\n    case str(a): pass",
    "g().send(None)",
    "i = g()\nnext(i)\ni.send(1)",
    "i = g()\nnext(i)\ni.throw(ValueError)",
    "i = g()\nnext(i)\ni.close()",
    "async def h():\n    async with x: pass\nh().send(None)",
    "async def h():\n    async for _ in x: pass\nh().send(None)",
    "async def h(): await x\nh().send(None)",
    "async def h(): return [a async for a in x]\nh().send(None)",
    "try: raise x\nexcept Exception: pass",
    "raise ValueError from x",
    "try: pass\nexcept x: pass\ntry: raise ValueError\nexcept x: pass",
    "try: raise ExceptionGroup('', [ValueError()])\nexcept* x: pass",
    "class C(x): pass",
    "class C(metaclass=x): pass",
    "@x\ndef h(): pass",
    "x[0], x[1:] = 1, [2]",
    "del x[0]",
    "x += 1",
    "-x, x + 1, 1 - x, x @ x, x ** 2",
    "isinstance(1, x), issubclass(int, x)",
    "type T = x",
    "assert not x, x",
]


def test_the_language_and_builtins_look_up_only_the_names_in_the_table() -> None:
    import builtins

    looked_up: set[str] = set().union(*looked_up_by_methods_of(BUILTIN_TYPES).values())
    for name in dir(builtins):
        if callable(getattr(builtins, name)) and not name.startswith("_"):
            looked_up |= looked_up_when_run(f"builtins.{name}")
    looked_up -= {ANY_NAME}
    for code in _SYNTAX:
        names: set[str] = set()
        namespace = {"x": Recorder(names)}
        exec("def g():\n    yield from x", namespace)
        with contextlib.suppress(Exception), contextlib.redirect_stdout(io.StringIO()):
            exec(code, namespace)
        looked_up |= {name for name in names if not is_special(name)}
    assert looked_up - NAMES_THE_LANGUAGE_LOOKS_UP == set()
    assert {"keys", "write", "flush", "send", "throw", "close"} <= looked_up


_NEW_IN_PYTHON_3_8 = (
    [
        lambda make: (
            _with_member(functools.cached_property(lambda self: make())).member
        ),
        lambda make: typing.final(make),
    ]
    if sys.version_info >= (3, 8)
    else []
)


@pytest.mark.parametrize(
    "decorate_and_call",
    [
        lambda make: functools.lru_cache(maxsize=None)(make)(),
        lambda make: functools.lru_cache(maxsize=2)(make)(),
        lambda make: functools.wraps(make)(lambda: make())(),
        lambda make: functools.singledispatch(lambda argument: make())(1),
        lambda make: _with_member(
            functools.partialmethod(lambda self: make())
        ).member(),
        lambda make: typing.overload(make),
        lambda make: next(contextlib.contextmanager(lambda: (yield make()))().gen),
        *_NEW_IN_PYTHON_3_8,
    ],
)
def test_decorators_look_up_nothing_on_what_the_function_returns(
    decorate_and_call: Callable,
) -> None:
    assert record_result(decorate_and_call) == set()


def _use_partial(given: object) -> None:
    made = functools.partial(lambda *_, **__: None, given, key=given)
    made(given, other=given)
    functools.partial(made, given)()
    repr(made), made.__reduce__()
    functools.partial(given)()


def _use_partialmethod(given: object) -> None:
    method = functools.partialmethod(lambda *_, **__: None, given, key=given)
    _with_member(method).member(given, other=given)
    repr(method), repr(_with_member(method).member)
    _with_member(functools.partialmethod(method, given)).member()
    _with_member(functools.partialmethod(given)).member()


def _use_wraps(given: object) -> None:
    repr(functools.wraps(given)(lambda: None))
    functools.wraps(lambda: None)(given)


@pytest.mark.parametrize("use", [_use_partial, _use_partialmethod, _use_wraps])
def test_what_functools_keeps_is_not_looked_at(use: Callable) -> None:
    names: set[str] = set()
    use(Recorder(names))
    assert {name for name in names if not is_special(name)} == set()


_READ_BY_THE_DERIVATION = """
class partial:
    def __init__(self, x):
        x.from_a_class_that_does_not_run

def to_bytes(x): return b"" + bytes(x)
def same(x): return x

def rebound(x):
    x.before
    x = to_bytes(x)
    x.after

def rebound_to_itself(x):
    x = same(x)
    x.after

def rebound_sometimes(x):
    if unknown:
        x = to_bytes(x)
    x.after

def rebound_and_captured(x):
    x = to_bytes(x)
    (lambda: x.after)()

def attribute_by_getattr(x):
    function = getattr(x, "function")
    function(x, *unknown)

def only_for_another_type(x):
    while isinstance(x, int):
        x = x.of_an_int
"""


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("partial", set()),
        ("rebound", {"before"}),
        ("rebound_to_itself", {"after"}),
        ("rebound_sometimes", {"after"}),
        ("rebound_and_captured", {"after"}),
        ("attribute_by_getattr", {"function"}),
        ("only_for_another_type", set()),
    ],
)
def test_the_source_is_read_for_what_can_run(
    name: str, expected: set[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _READ_BY_THE_DERIVATION
    if name == "partial":
        source += "\nfrom _functools import partial\n"
    module_name = f"read_by_the_derivation_{name}"
    (tmp_path / f"{module_name}.py").write_text(source, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    names, why_any = looked_up_by_source(module_name, name)
    assert (names, why_any) == (expected, [])


def _with_member(member: object) -> typing.Any:
    kind = type("Kind", (), {"member": member})
    if hasattr(member, "__set_name__"):
        member.__set_name__(kind, "member")
    return kind()


@pytest.mark.parametrize(
    "path",
    sorted(names_looked_up.BASE_CLASSES_THAT_LOOK_UP_NOTHING_ON_THEIR_ATTRIBUTES),
)
def test_base_classes_look_up_nothing_on_what_a_subclass_keeps(path: str) -> None:
    if path == "unittest.IsolatedAsyncioTestCase" and sys.version_info < (3, 8):
        pytest.skip(f"{path} is new in Python 3.8")
    base = getattr(unittest, path.rpartition(".")[2])
    looked_up: set[str] = set()
    for name in [
        "order",
        *(
            name
            for name in vars(unittest.TestCase)
            if not name.startswith("__") and not callable(getattr(base, name))
        ),
    ]:

        class Tests(base):
            def setUp(self) -> None:
                setattr(self, name, Recorder(looked_up))

            def test_passing(self) -> None:
                self.assertEqual("a", "a")

            def test_failing(self) -> None:
                self.assertEqual(["a"] * 50, ["b"] * 50, "message")

        result = unittest.TextTestRunner(stream=io.StringIO()).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
        )
        assert result.testsRun == 2
    assert {
        name for name in looked_up if not is_special(name)
    } <= NAMES_THE_LANGUAGE_LOOKS_UP


def test_abstract_classes_and_protocols_look_for_only_the_names_in_the_table() -> None:
    script = Path(__file__).with_name("derived_type_checks.py")
    output = subprocess.run(
        [sys.executable, "-I", str(script)], capture_output=True, text=True, check=True
    ).stdout
    derived = json.loads(output)
    missing = {
        kind: names for kind, names in derived["names"].items()
        if not set(names) <= set(NAMES_CHECKED_BY_TYPES.get(kind, "").split())
    }  # fmt: skip
    assert missing == {}, "NAMES_CHECKED_BY_TYPES does not have these"
    assert derived["names"]["Generator"] == ["close", "send", "throw"]
    assert set(derived["metaclasses"]) <= _METACLASSES_THAT_ANSWER_ISINSTANCE


_METACLASSES_THAT_ANSWER_ISINSTANCE = {
    "ast._ABC", "_py_abc.ABCMeta", "abc.ABCMeta", "builtins.type", "collections.abc._DeprecateByteStringMeta", "types.UnionType", "types.GenericAlias",
    "typing._AnyMeta", "typing._BaseGenericAlias", "typing._CallableGenericAlias", "typing._DeprecatedGenericAlias", "typing._SpecialForm", "typing._GenericAlias", "typing._ProtocolMeta",
    "typing._SpecialGenericAlias", "typing._TypedDictMeta", "typing._UnionGenericAlias", "typing._UnionGenericAliasMeta",
    # before Python 3.7:
    "typing.AnyMeta", "typing.CallableMeta", "typing.UnionMeta", "typing._FrozenSetMeta",
    "typing.GenericMeta", "typing.TupleMeta", "typing.TypeVar", "typing._Any", "typing._ForwardRef", "typing._NoReturn", "typing._TypeAlias", "typing._Union",
}  # fmt: skip
"""ABCMeta asks `__subclasshook__`, _ProtocolMeta looks for the members, and the others look for none.

ast._ABC, which Python has before 3.14, looks for `value` only on an `ast.Constant`."""


@pytest.mark.parametrize(
    "pattern",
    [
        "{'a': 1}",
        "{'a': 1, **rest}",
        "[1, *_]",
        "{}",
        "int()",
        "str(a)",
        "{'a': [x]} | [x]",
    ],
)
@pytest.mark.skipif(
    sys.version_info < (3, 10), reason="the match statement is new in Python 3.10"
)
@pytest.mark.parametrize(
    "kind",
    [
        None,
        collections.abc.Mapping,
        collections.abc.MutableMapping,
        collections.abc.Sequence,
    ],
)
def test_patterns_look_up_only_the_names_in_the_table(
    pattern: str, kind: type | None
) -> None:
    class Registered(Recorder):
        pass

    if kind is not None:
        kind.register(Registered)
    names: set[str] = set()
    with contextlib.suppress(Exception):
        exec(
            f"match subject:\n    case {pattern}: pass", {"subject": Registered(names)}
        )
    names = {name for name in names if not is_special(name)}
    assert names <= NAMES_THE_LANGUAGE_LOOKS_UP | NAMES_A_MAPPING_PATTERN_LOOKS_UP
    if (
        pattern == "{'a': 1}"
        and kind is not None
        and issubclass(kind, collections.abc.Mapping)
    ):
        assert names == {"get"}


def test_computed_names_are_those_that_the_derivation_takes_them_for() -> None:
    assert all(
        is_special(name)
        for name in functools.WRAPPER_ASSIGNMENTS + functools.WRAPPER_UPDATES
    )
