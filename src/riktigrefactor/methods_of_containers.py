"""Which arguments the methods of Python's containers can give back, derived from the running Python.

Each method of `list`, `tuple`, `dict`, `set`, `frozenset`, and the containers of `collections` is called on a small
container, with arguments that are new objects, each iterable over one more new object: once with objects that are all
equal, so that lookups find them, and once with objects that are equal only to themselves. An argument can come back when its
object, or the object that it holds, is in what the method gives, as the default of `dict.get` and the items of the
argument of `set.union` are; the key of `dict.get` never is. A method that no call of a known number of arguments runs is
unknown, so all of its arguments count.
"""

import collections
import functools
import inspect
import itertools
from collections.abc import Callable

_CONTAINERS: tuple[type, ...] = (
    list, tuple, dict, set, frozenset, collections.deque, collections.Counter, collections.OrderedDict, collections.defaultdict,
)  # fmt: skip
_MOST_ARGUMENTS_TRIED = 3


class _Held:
    """When matching, equal to anything and with one hash, so that a lookup or a set operation finds it, whichever object
    it then keeps; otherwise equal only to itself, so that nothing finds it."""

    def __init__(self, matching: bool) -> None:
        self.matching = matching

    def __eq__(self, other: object) -> bool:
        return self.matching or other is self

    def __hash__(self) -> int:
        return 0 if self.matching else id(self)


class _Argument(_Held):
    """Hashable, iterable over one object of its own, and an index, so that most methods accept it."""

    def __init__(self, matching: bool) -> None:
        super().__init__(matching)
        self.held = _Held(matching)

    def __iter__(self):  # noqa: ANN204 - an iterator of the held object
        return iter([self.held])

    def __index__(self) -> int:
        return 0

    def __len__(self) -> int:
        return 1


def arguments_given_back(name: str) -> frozenset[int] | None:
    """The positions of the arguments that the container method of that name can give back; None when unknown."""
    return _table().get(name)


def is_method_of_a_container(name: str) -> bool:
    return name in _table()


@functools.cache
def _table() -> dict[str, frozenset[int] | None]:
    found: dict[str, frozenset[int] | None] = {}
    for kind in _CONTAINERS:
        for name in dir(kind):
            if name.startswith("_") or not callable(getattr(kind, name)):
                continue
            positions = _positions_given_back(kind, name)
            known = found.get(name, frozenset())
            found[name] = None if positions is None or (name in found and known is None) else known | positions
    return found


def _positions_given_back(kind: type, name: str) -> frozenset[int] | None:
    positions: set[int] = set()
    has_run = False
    for count, matching in itertools.product(_numbers_of_arguments(getattr(kind, name)), (True, False)):
        arguments = [_Argument(matching) for _ in range(count)]
        try:
            result = getattr(_sample(kind, matching), name)(*arguments)
        except Exception:  # noqa: BLE001 - a call that does not run gives nothing back
            continue
        has_run = True
        held = _objects_in(result, 0)
        positions |= {i for i, a in enumerate(arguments) if id(a) in held or id(a.held) in held}
    return frozenset(positions) if has_run else None


def _numbers_of_arguments(method: Callable) -> range:
    try:
        parameters = list(inspect.signature(method).parameters.values())[1:]
    except (TypeError, ValueError):
        return range(_MOST_ARGUMENTS_TRIED + 1)
    variable = (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
    positional = [p for p in parameters if p.kind not in variable]
    required = [p for p in positional if p.default is inspect.Parameter.empty]
    most = _MOST_ARGUMENTS_TRIED if any(p.kind is inspect.Parameter.VAR_POSITIONAL for p in parameters) else len(positional)
    return range(len(required), max(most, len(positional)) + 1)


def _sample(kind: type, matching: bool) -> object:
    if issubclass(kind, collections.defaultdict):
        return kind(None, {_Held(matching): _Held(matching)})
    if issubclass(kind, dict):
        return kind({_Held(matching): _Held(matching)})
    return kind([_Held(matching)])


def _objects_in(value: object, depth: int) -> set[int]:
    found = {id(value)}
    if depth > 3 or isinstance(value, (str, bytes, int, float, complex)):
        return found
    if isinstance(value, dict):
        value = [*value.keys(), *value.values()]
    try:
        items = list(itertools.islice(iter(value), 50))
    except TypeError:
        return found
    for item in items:
        found |= _objects_in(item, depth + 1)
    return found
