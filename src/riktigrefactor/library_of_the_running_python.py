# ruff: noqa
"""What the standard library and the builtins of the running Python are, in plain data.

Only `Target` asks this module, which has no knowledge of the workspace, so that the probe can run it.
It must run on every Python that a project can have, without npm/older_python.py.
"""

import abc
import ast
import builtins
import copyreg
import importlib
import importlib.util
import inspect
import operator
import re
import site
import types
import typing
import warnings

from riktigrefactor.names_of_the_running_python import (
    MODULES_THAT_DO_SOMETHING_WHEN_IMPORTED,
    STANDARD_LIBRARY_MODULES,
)
from riktigrefactor.standard_object import (
    CLASS,
    MODULE,
    OTHER_OBJECT,
    StandardObject,
)


class _MissingError(Exception):
    pass


_DESCRIPTIONS = {}  # type: dict[int, tuple[StandardObject, object]]
"""By the identity of the object, which is kept, so that no other object can get its identity."""
_OBJECTS = {}  # type: dict[tuple[str, str], object]
_TYPES = {  # type: dict[str, type]
    "EllipsisType": type(...),  # new in `types` in Python 3.10, as is `NoneType`
    "NoneType": type(None),
    **{name: found for name, found in vars(types).items() if isinstance(found, type)},
}
"""Many builtin types have a name that leads nowhere, such as `builtins.generator`."""
_NAMES_OF_TYPES = {
    id(found): name for name, found in sorted(_TYPES.items(), reverse=True)
}


def standard_object(module, path):
    # type: (str, str) -> StandardObject | None
    """None also for `None`, which is what some names have on other systems."""
    try:
        found = _find(module, path) if path else None
    except _MissingError:
        return None
    return None if found is None else _described(found, module, path)


def kind_of_member(module, name):
    # type: (str, str) -> str | None
    """None when the module does not have it."""
    if not name:
        return None
    try:
        return _kind_of(_find(module, name))
    except _MissingError:
        return None


def _find(module, path):
    # type: (str, str) -> object
    top = module.partition(".")[0]
    if (
        top not in STANDARD_LIBRARY_MODULES
        or top in MODULES_THAT_DO_SOMETHING_WHEN_IMPORTED
    ):
        raise _MissingError
    try:
        found = importlib.import_module(module)  # type: object
        for name in path.split(".") if path else ():
            found = getattr(found, name)
    except (ImportError, AttributeError) as error:
        raise _MissingError from error
    return found


def _kind_of(found):
    # type: (object) -> str
    if isinstance(found, type):
        return CLASS
    return MODULE if isinstance(found, types.ModuleType) else OTHER_OBJECT


def _described(found, module, path):
    # type: (object, str, str) -> StandardObject
    """Of the object that the path leads to."""
    if id(found) not in _DESCRIPTIONS:
        kind = _kind_of(found)
        name = getattr(found, "__name__", None)
        if not isinstance(name, str):
            name = path.rpartition(".")[2]  # as for `typing.List` before Python 3.10
        own_module, own_path = _own_path(found) or (module, path)
        _DESCRIPTIONS[id(found)] = (
            StandardObject(own_module, own_path, name, kind),
            found,
        )
        _OBJECTS[own_module, own_path] = found
    return _DESCRIPTIONS[id(found)][0]


def _own_path(found):
    # type: (object) -> tuple[str, str] | None
    """The name that the object has itself, unless that leads to nothing or to another object, as for a class of
    `_pydatetime`.
    """
    if id(found) in _NAMES_OF_TYPES:
        return "types", _NAMES_OF_TYPES[id(found)]
    module = getattr(found, "__module__", None)  # type: object
    path = getattr(found, "__qualname__", None)  # type: object
    if isinstance(found, types.ModuleType):
        module, path = found.__name__, ""
    if not isinstance(module, str) or not isinstance(path, str):
        return None
    try:
        return (module, path) if _find(module, path) is found else None
    except _MissingError:
        return None


def _described_class(found, owner, how):
    # type: (type, StandardObject, str) -> StandardObject
    """Of a class that is reached from the owner, and may have no name in any module."""
    return _described(found, owner.module, (owner.path + "." + how).lstrip("."))


def _object_of(described):
    # type: (StandardObject) -> object
    return _object_at(described.module, described.path)


def _class_of(described):
    # type: (StandardObject) -> type
    found = _object_of(described)
    assert isinstance(found, type)
    return found


def _object_at(module, path):
    # type: (str, str) -> object
    if (module, path) in _OBJECTS:
        return _OBJECTS[module, path]
    if module == "types" and path in _TYPES:
        return _TYPES[path]
    return _find(module, path)


def metaclass_of(described):
    # type: (StandardObject) -> StandardObject
    return _described_class(type(_object_of(described)), described, "__class__")


def is_abstract(described):
    # type: (StandardObject) -> bool
    """Before Python 3.11, `Mapping[str, int]` counts as a class, and as an abstract one, although `type` says
    `GenericAlias`.
    """
    return isinstance(_object_of(described), abc.ABCMeta)


def mro_of(described):
    # type: (StandardObject) -> tuple[StandardObject, ...]
    return tuple(
        _described_class(ancestor, described, "__mro__[%d]" % number)
        for number, ancestor in enumerate(_class_of(described).__mro__)
    )


def is_subclass(described, of):
    # type: (StandardObject, StandardObject) -> bool
    """As `issubclass` says, which also counts what an abstract class recognizes by its methods; it raises `TypeError`
    for some protocols.
    """
    return issubclass(_class_of(described), _class_of(of))


def has_attribute(described, name):
    # type: (StandardObject, str) -> bool
    return hasattr(_object_of(described), name)


def names_in_class_body(described):
    # type: (StandardObject) -> frozenset[str]
    """What the class defines itself, without what it inherits."""
    return frozenset(vars(_object_of(described)))


def listed_names(described):
    # type: (StandardObject) -> frozenset[str]
    """What `dir` gives."""
    return frozenset(dir(_object_of(described)))


def generic_origin_of(described):
    # type: (StandardObject) -> StandardObject | None
    """`dict` for `typing.Dict`."""
    origin = getattr(_object_of(described), "__origin__", None)
    if origin is None:
        return None
    return _described(origin, described.module, described.path + ".__origin__")


def classes_it_stands_for(described):
    # type: (StandardObject) -> tuple[StandardObject, ...] | None
    """The classes that a base class of the standard library makes the class inherit from, as NamedTuple does."""
    found = _object_of(described)
    if isinstance(found, type) and found is not typing.NamedTuple:
        return (described,)
    try:
        derived = types.new_class(  # type: object
            "Derived", (found,), exec_body=lambda body: body.update(__module__=__name__)
        )
        if not isinstance(derived, type):
            return None  # `_Call`, for `unittest.mock.call`, which answers `__mro__` with anything before Python 3.7
        return tuple(
            _described_class(ancestor, described, "<derived>.__mro__[%d]" % number)
            for number, ancestor in enumerate(derived.__mro__)
            if number > 0
        )
    except Exception:
        return None


def is_kind_of_a_node(name):
    # type: (str) -> bool
    """Whether `ast.NodeVisitor` calls `visit_` and the name for some node; nothing is only an `ast.expr`."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # for a class of nodes that is deprecated
        node = getattr(ast, name, None)
    if not (isinstance(node, type) and issubclass(node, ast.AST)):
        return False
    is_a_kind_of_nodes = ast.AST in node.__bases__ and bool(node.__subclasses__())
    return node is not ast.AST and not is_a_kind_of_nodes


def names_that_builtins_has():
    # type: () -> frozenset[str]
    """What `hasattr(builtins, name)` holds for, which includes `__class__`."""
    return frozenset([*dir(builtins), *dir(types.ModuleType)])


def global_names(module):
    # type: (str) -> frozenset[str]
    """Without those that the module computes when they are read."""
    try:
        return frozenset(vars(_find(module, "")))
    except _MissingError:
        return frozenset()


def global_names_of_every_module():
    # type: () -> frozenset[str]
    """Such as `__name__`."""
    return frozenset(vars(types.ModuleType("any")))


def names_a_star_import_binds(module):
    # type: (str) -> frozenset[str] | None
    try:
        found = _find(module, "")
    except _MissingError:
        return None
    return frozenset(
        getattr(
            found, "__all__", [name for name in vars(found) if not name.startswith("_")]
        )
    )


def reading_it_warns(module, name):
    # type: (str, str) -> bool
    """As `ast.Num` does. The module may keep the name among its globals once something has read it, so ask its
    `__getattr__` itself.
    """
    compute = vars(_find(module, "")).get("__getattr__")
    if compute is None:
        return False
    with warnings.catch_warnings(record=True) as warned:
        warnings.simplefilter("always")
        try:
            compute(name)
        except AttributeError:
            return False
    return bool(warned)


def has_module(top_level_module):
    # type: (str) -> bool
    """Also one that is installed; True when that is not certain."""
    try:
        return importlib.util.find_spec(top_level_module) is not None
    except (ImportError, ValueError):
        return True


def attributes_with_internals_of_functions():
    # type: () -> frozenset[str]
    """Such as `f_code`, `co_consts` and `gi_frame`."""
    types_with_internals = (
        getattr(types, "AsyncGeneratorType", types.GeneratorType),  # new in Python 3.6
        types.CodeType,
        types.CoroutineType,
        types.FrameType,
        types.GeneratorType,
        types.TracebackType,
    )
    return frozenset(
        {
            name
            for internal_type in types_with_internals
            for name in dir(internal_type)
            if re.match(r"(ag|co|cr|f|gi|tb)_", name)
        }
        | {"cell_contents"}
    )


def functions_creating_a_class_with_keywords():
    # type: () -> frozenset[str]
    """Such as `types.new_class(name, bases, kwds)`, derived from their signatures."""
    return frozenset(
        "types." + name
        for name, function in vars(types).items()
        if inspect.isfunction(function)
        and "kwds" in inspect.signature(function).parameters
    )


def names_giving_keywords_for_new():
    # type: () -> frozenset[str]
    """`copyreg.__newobj_ex__`, which `__reduce__` can give with any class and keywords."""
    return frozenset(
        name
        for name in vars(copyreg)
        if name.endswith("_ex__") and callable(getattr(copyreg, name))
    )


def functions_of_site():
    # type: () -> frozenset[str]
    return frozenset(
        name for name, member in vars(site).items() if inspect.isfunction(member)
    )


# ---- annotations ----


class _ClassOfTheProgram:
    """Stands for a class of the workspace in an annotation that is evaluated here."""


def gives_an_annotation(expression):
    # type: (Expression) -> bool
    """Whether evaluating it, with objects of the standard library, gives something other than a string or an error.

    It is one of `("constant", value)`, `("standard object", module, path)`, `("class of the program",)`,
    `("TypeVar",)`, `("NewType",)`, `("subscript", generic, argument)`, `("or", left, right)`, `("tuple", *items)`, and
    `("list", *items)`, where the parts are such expressions too.
    """
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return not isinstance(_evaluated(expression), str)
    except (
        Exception
    ):  # a wrong annotation, such as `List[int, int]`, can raise anything
        return False


def _evaluated(expression):
    # type: (Expression) -> object
    kind, *parts = expression
    if kind == "constant":
        return parts[0]
    if kind == "standard object":
        module, path = parts
        assert isinstance(module, str)
        assert isinstance(path, str)
        return _object_at(module, path)
    if kind == "class of the program":
        return _ClassOfTheProgram
    if kind == "TypeVar":
        return typing.TypeVar("T")
    if kind == "NewType":
        return typing.NewType("N", int)
    values = [_evaluated(part) for part in parts if isinstance(part, tuple)]
    if kind == "subscript":
        generic, argument = values
        if generic is _ClassOfTheProgram:
            raise TypeError("it may have a `__class_getitem__`")
        return operator.getitem(generic, argument)  # type: ignore[call-overload]
    if kind == "or":
        return operator.or_(*values)
    return values if kind == "list" else tuple(values)
