"""What the copy of the tool for Python 3.5 and 3.6 uses in place of newer parts of Python.

`older_python.py` puts this in the copy as `riktigrefactor.older_python` and makes the code refer to it.
"""

# ruff: noqa: A002, ANN204, EM103, N801, UP032

import ast
import collections
import inspect
import json
import pathlib
import subprocess
import sys

_MISSING = object()


class _InNoSyntaxTree(ast.AST):
    """For the classes of nodes that the running Python does not have."""


JoinedStr = getattr(ast, "JoinedStr", _InNoSyntaxTree)
FormattedValue = getattr(ast, "FormattedValue", _InNoSyntaxTree)
AnnAssign = getattr(ast, "AnnAssign", _InNoSyntaxTree)

if hasattr(ast, "Constant"):
    Constant = ast.Constant
else:

    class Constant(ast.expr):
        """`syntax_trees` replaces the nodes of Python 3.5 for constants with these."""

        _fields = ("value",)


if sys.version_info >= (3, 6):
    ordered_dict = dict
    ordered_defaultdict = collections.defaultdict
else:

    class ordered_dict(collections.OrderedDict):
        """Unlike an OrderedDict, it is equal to a dictionary with the same items in another order."""

        __eq__ = dict.__eq__
        __ne__ = dict.__ne__
        __hash__ = None

    class ordered_defaultdict(ordered_dict):
        def __init__(self, default_factory):
            super().__init__()
            self.default_factory = default_factory

        def __missing__(self, key):
            self[key] = value = self.default_factory()
            return value


def get_docstring(node, clean=True):
    """`ast.get_docstring`, which does not know `Constant` before Python 3.6."""
    statement = node.body[0] if node.body else None
    if not isinstance(statement, ast.Expr) or not isinstance(statement.value, Constant):
        return None
    text = statement.value.value
    if not isinstance(text, str):
        return None
    return inspect.cleandoc(text) if clean else text


def loads(text):
    return json.loads(text, object_pairs_hook=ordered_dict)


def resolved(path):
    """`Path.resolve`, which raises an error for a path that does not exist before Python 3.6."""
    try:
        return path.resolve()
    except FileNotFoundError:
        absolute = path.absolute()
        return resolved(absolute.parent) / absolute.name


def is_ascii(text):
    return all(ord(character) < 128 for character in text)


def run(
    command,
    *,
    capture_output=False,
    text=False,
    encoding=None,
    errors="strict",
    **others,
):
    """`subprocess.run`, whose parameters capture_output and text are new in Python 3.7, and encoding and errors in 3.6."""
    if sys.version_info < (3, 6):
        command = [str(p) if isinstance(p, pathlib.PurePath) else p for p in command]
        if others.get("cwd") is not None:
            others["cwd"] = str(others["cwd"])
    if capture_output:
        others.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    given = others.get("input")
    if isinstance(given, str):
        others["input"] = given.encode(encoding or "utf-8", errors)
    if not (text or encoding):
        return subprocess.run(command, **others)
    try:
        result = subprocess.run(command, **others)
    except subprocess.CalledProcessError as error:
        _decode(error, encoding, errors)
        raise
    _decode(result, encoding, errors)
    return result


def _decode(result, encoding, errors):
    for stream in ("stdout", "stderr"):
        output = getattr(result, stream)
        if isinstance(output, bytes):
            decoded = output.decode(encoding or "utf-8", errors)
            setattr(result, stream, decoded.replace("\r\n", "\n"))


class FrozenInstanceError(AttributeError):
    pass


class _Field:
    def __init__(self, default, default_factory, init, repr):
        self.default = default
        self.default_factory = default_factory
        self.init = init
        self.repr = repr
        self.name = None


def field(*, default=_MISSING, default_factory=_MISSING, init=True, repr=True):
    return _Field(default, default_factory, init, repr)


def dataclass(cls=None, *, eq=True, order=False, frozen=False):
    """`dataclasses.dataclass`, for classes whose `_names_of_fields` replaces their annotations."""

    def decorate(kind):
        return _with_methods(kind, eq=eq, order=order, frozen=frozen)

    return decorate if cls is None else decorate(cls)


def _with_methods(cls, *, eq, order, frozen):
    fields = collections.OrderedDict()
    for base in reversed(cls.__mro__[1:]):
        fields.update(getattr(base, "_fields_of_dataclass", {}))
    for name in cls.__dict__["_names_of_fields"]:
        default = cls.__dict__.get(name, _MISSING)
        made = default if isinstance(default, _Field) else field(default=default)
        made.name = name
        fields[name] = made
        if made.default is not _MISSING:
            setattr(cls, name, made.default)
        elif name in cls.__dict__:
            delattr(cls, name)
    cls._fields_of_dataclass = fields
    if "__init__" not in cls.__dict__:
        cls.__init__ = _init_of(cls, fields.values())
    names = tuple(fields)

    def values(instance):
        return tuple(getattr(instance, name) for name in names)

    if "__repr__" not in cls.__dict__:
        cls.__repr__ = lambda self: "{}({})".format(
            type(self).__qualname__,
            ", ".join(
                "{}={!r}".format(f.name, getattr(self, f.name))
                for f in fields.values()
                if f.repr
            ),
        )
    if eq:
        has_own_hash = cls.__dict__.get("__hash__") is not None
        if "__eq__" not in cls.__dict__:

            def is_equal(self, other):
                if other.__class__ is not self.__class__:
                    return NotImplemented
                return values(self) == values(other)

            cls.__eq__ = is_equal
        if not has_own_hash:
            cls.__hash__ = (lambda self: hash(values(self))) if frozen else None
    if order:
        cls.__lt__ = lambda self, other: values(self) < values(other)
        cls.__le__ = lambda self, other: values(self) <= values(other)
        cls.__gt__ = lambda self, other: values(self) > values(other)
        cls.__ge__ = lambda self, other: values(self) >= values(other)
    if frozen:

        def refuse(self, name, *_):
            raise FrozenInstanceError("cannot change field {!r}".format(name))

        cls.__setattr__ = refuse
        cls.__delattr__ = refuse
    return cls


def _init_of(cls, fields):
    parameters, body = ["self"], []
    namespace = {"_MISSING": _MISSING, "_set": object.__setattr__}
    for each in fields:
        name = each.name
        namespace["_default_" + name] = each.default
        namespace["_factory_" + name] = each.default_factory
        has_factory = each.default_factory is not _MISSING
        if each.init:
            has_default = has_factory or each.default is not _MISSING
            default = "_MISSING" if has_factory else "_default_" + name
            parameters.append(name + "=" + default if has_default else name)
            if has_factory:
                body.append("if {0} is _MISSING: {0} = _factory_{0}()".format(name))
        else:
            source = "_factory_{}()" if has_factory else "_default_{}"
            body.append("{} = {}".format(name, source.format(name)))
        body.append("_set(self, {0!r}, {0})".format(name))
    if hasattr(cls, "__post_init__"):
        body.append("self.__post_init__()")
    source = "def __init__({}):\n    {}\n".format(
        ", ".join(parameters), "\n    ".join(body or ["pass"])
    )
    exec(source, namespace)
    return namespace["__init__"]


def replace(instance, **changes):
    values = {
        each.name: getattr(instance, each.name)
        for each in instance._fields_of_dataclass.values()
        if each.init
    }
    values.update(changes)
    return type(instance)(**values)
