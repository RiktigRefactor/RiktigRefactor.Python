"""The Python that a workspace is checked against, and what only that Python can say about the workspace's code.

Every question about a version of Python that is about the checked code, not about the Python that runs the tool, belongs
here. Questions and answers are plain data, so that another process, run by that Python, can answer them later. For now
the running Python answers.
"""

from __future__ import annotations

import functools
import symtable
import sys
import types
import warnings
from collections.abc import Iterator
from dataclasses import dataclass

from riktigrefactor import library_of_the_running_python as library
from riktigrefactor import module_attributes, standard_library
from riktigrefactor.standard_object import Expression, StandardObject, builtin_class


class DoesNotCompileError(Exception):
    """The attributes are those of `SyntaxError`."""

    def __init__(self, message: str, lineno: int | None, offset: int | None) -> None:
        super().__init__(message)
        self.lineno = lineno
        self.offset = offset


@dataclass(frozen=True)
class CompiledScope:
    """What the compiler decided for a scope, as `symtable` says."""

    kind: str
    """Such as "module", "function", or "class"."""
    name: str
    line: int
    parameters: tuple[str, ...]
    """Of a function or lambda, in order; those of a comprehension too, such as `.0`."""
    names: dict[str, str]
    """How each name is looked up: "free", "declared global", "local", or "implicit global"."""
    children: tuple[CompiledScope, ...]


@dataclass(frozen=True)
class CompiledCode:
    """The code object of a module, function, class, or other scope."""

    name: str
    first_line: int
    """Of a definition, that of its first decorator."""
    cells: frozenset[str]
    """The variables that inner scopes use, which include `__class__` for a class whose methods use `super()`."""
    generator_and_coroutine_flags: int
    """Tell a plain function, a generator, a coroutine, and an asynchronous generator apart."""


@dataclass(frozen=True)
class Target:
    version: tuple[int, int]

    @property
    def evaluates_annotations_lazily(self) -> bool:
        """Only when something reads them, also without `from __future__ import annotations`."""
        return self.version >= (3, 14)

    @property
    def may_test_operands_again(self) -> bool:
        """`if a and b:` and `if a or b:` may make a value of the condition and test it, instead of jumping on each operand."""
        return self.version < (3, 7)

    @property
    def has_annotated_variables(self) -> bool:
        return self.version >= (3, 6)

    @property
    def needs_parentheses_around_annotated_values(self) -> bool:
        """`x: tuple = (1, 2)` compiles, and `x: tuple = 1, 2` does not; the same holds for `yield`."""
        return self.version < (3, 8)

    def check_compiles(self, path: str, text: str) -> None:
        """Raises `DoesNotCompileError`, or `RecursionError`."""
        _compiled(path, text)

    def compiled_codes(self, path: str, text: str) -> tuple[CompiledCode, ...]:
        """The code of the module and of every scope in it; raises `DoesNotCompileError`, or `RecursionError`."""
        return tuple(
            CompiledCode(
                code.co_name,
                code.co_firstlineno,
                frozenset(code.co_cellvars),
                code.co_flags & _GENERATOR_AND_COROUTINE_FLAGS,
            )
            for code in _code_objects(_compiled(path, text))
        )

    def module_scope(self, path: str, text: str) -> CompiledScope:
        """Raises `DoesNotCompileError`, or `RecursionError`."""
        try:
            table = symtable.symtable(text, path, "exec")
        except (SyntaxError, ValueError) as error:
            raise _does_not_compile(error) from error
        return _scope_of(table)

    # ---- objects of the standard library, and builtins ----

    @functools.lru_cache(maxsize=None)
    def standard_object(self, module: str, path: str) -> StandardObject | None:
        """What the dotted path is in the module, which is `builtins` for a builtin; None when it is `None`, too."""
        return library.standard_object(module, path)

    @functools.lru_cache(maxsize=None)
    def kind_of_member(self, module: str, name: str) -> str | None:
        """That of a `StandardObject`, also for a member that is `None`; None when the module does not have it."""
        return library.kind_of_member(module, name)

    @functools.lru_cache(maxsize=None)
    def is_subclass(self, one: StandardObject, of: StandardObject) -> bool:
        """As `issubclass` says, which raises `TypeError` for some protocols."""
        return library.is_subclass(one, of)

    @functools.lru_cache(maxsize=None)
    def metaclass_of(self, found: StandardObject) -> StandardObject:
        return library.metaclass_of(found)

    @functools.lru_cache(maxsize=None)
    def is_abstract(self, found: StandardObject) -> bool:
        """Whether its metaclass is `ABCMeta`, so that any class can count as a subclass of it."""
        return library.is_abstract(found)

    @functools.lru_cache(maxsize=None)
    def mro_of(self, found: StandardObject) -> tuple[StandardObject, ...]:
        return library.mro_of(found)

    @functools.lru_cache(maxsize=None)
    def names_in_class_body(self, found: StandardObject) -> frozenset[str]:
        """What the class defines itself, without what it inherits."""
        return library.names_in_class_body(found)

    @functools.lru_cache(maxsize=None)
    def listed_names(self, found: StandardObject) -> frozenset[str]:
        """What `dir` gives."""
        return library.listed_names(found)

    @functools.lru_cache(maxsize=None)
    def has_attribute(self, found: StandardObject, name: str) -> bool:
        """Also one that `dir` does not list, such as that of a metaclass."""
        return library.has_attribute(found, name)

    @functools.lru_cache(maxsize=None)
    def generic_origin_of(self, found: StandardObject) -> StandardObject | None:
        """`dict` for `typing.Dict`."""
        return library.generic_origin_of(found)

    @functools.lru_cache(maxsize=None)
    def classes_it_stands_for(
        self, found: StandardObject
    ) -> tuple[StandardObject, ...] | None:
        """The classes that a base class of the standard library makes the class inherit from, as NamedTuple does."""
        return library.classes_it_stands_for(found)

    @functools.lru_cache(maxsize=None)
    def is_kind_of_a_node(self, name: str) -> bool:
        """Whether `ast.NodeVisitor` calls `visit_` and the name, as for `Name`, and not `expr`."""
        return library.is_kind_of_a_node(name)

    def is_builtin_exception(self, name: str) -> bool:
        """Not `BaseException`, `GeneratorExit` and the like."""
        found = self.standard_object("builtins", name)
        return (
            found is not None
            and found.is_class
            and self.is_subclass(found, builtin_class("Exception"))
        )

    def gives_an_annotation(self, expression: Expression) -> bool:
        """Whether an annotation evaluates to something other than a string or an error; see the library's docstring."""
        return library.gives_an_annotation(expression)

    def has_module(self, top_level_module: str) -> bool:
        """Also one that is installed, which can change; True when that is not certain."""
        return library.has_module(top_level_module)

    @property
    def has_dataclasses(self) -> bool:
        return self.has_module("dataclasses")

    # ---- names of the standard library ----

    def standard_library_modules(self) -> frozenset[str]:
        """Without those inside packages, such as `os.path`."""
        return standard_library.STANDARD_LIBRARY_MODULES

    def is_of_the_standard_library(self, path: str) -> bool:
        """Whether the first name of the dotted path is that of a standard module, as for `os.path.join`."""
        return path.partition(".")[0] in self.standard_library_modules()

    def is_name_of_a_builtin(self, name: str) -> bool:
        """Not an attribute that the module has as every module does, such as `__name__`."""
        return name in self._names_of_builtins()

    @functools.lru_cache(maxsize=None)
    def _names_of_builtins(self) -> frozenset[str]:
        return self.global_names("builtins") - library.global_names_of_every_module()

    def builtins_has(self, name: str) -> bool:
        """As `hasattr(builtins, name)` says, which holds for `__name__` and `__class__` too."""
        return name in self._names_that_builtins_has()

    @functools.lru_cache(maxsize=None)
    def _names_that_builtins_has(self) -> frozenset[str]:
        return library.names_that_builtins_has()

    @functools.lru_cache(maxsize=None)
    def global_names(self, module: str) -> frozenset[str]:
        """Those of a standard module, without what it computes when it is read."""
        return library.global_names(module)

    @functools.lru_cache(maxsize=None)
    def names_a_star_import_binds(self, module: str) -> frozenset[str] | None:
        """None for a module that is not a standard one."""
        return library.names_a_star_import_binds(module)

    @functools.lru_cache(maxsize=None)
    def reading_it_warns(self, module: str, name: str) -> bool:
        """As `ast.Num` does."""
        return library.reading_it_warns(module, name)

    @functools.lru_cache(maxsize=None)
    def attributes_with_internals_of_functions(self) -> frozenset[str]:
        """Such as `f_code`, `co_consts` and `gi_frame`."""
        return library.attributes_with_internals_of_functions()

    @functools.lru_cache(maxsize=None)
    def functions_creating_a_class_with_keywords(self) -> frozenset[str]:
        """The paths of functions such as `types.new_class(name, bases, kwds)`."""
        return library.functions_creating_a_class_with_keywords()

    @functools.lru_cache(maxsize=None)
    def names_giving_keywords_for_new(self) -> frozenset[str]:
        """`copyreg.__newobj_ex__`, which `__reduce__` can give with any class and keywords."""
        return library.names_giving_keywords_for_new()

    @property
    def has_copy_replace(self) -> bool:
        """`copy.replace(obj, x=1)`, which calls `obj.__replace__(x=1)`, is new in Python 3.13."""
        return self.kind_of_member("copy", "replace") is not None

    @functools.lru_cache(maxsize=None)
    def functions_of_site(self) -> frozenset[str]:
        return library.functions_of_site()

    @functools.lru_cache(maxsize=None)
    def attributes_reaching_the_namespace(self) -> frozenset[str]:
        """Of a module object, such as `__dict__`."""
        return module_attributes.attributes_reaching_the_namespace()

    @functools.lru_cache(maxsize=None)
    def _plain_attributes_of_modules(self) -> frozenset[str]:
        return module_attributes.plain_attributes()

    def reading_it_lets_the_module_escape(
        self, name: str, is_bound_by_the_module: bool
    ) -> bool:
        """Reading `module.name` hands out the module's namespace, unless it is a name the module binds or a plain
        attribute of every module.
        """
        if name in self.attributes_reaching_the_namespace():
            return True
        return (
            not is_bound_by_the_module
            and name not in self._plain_attributes_of_modules()
        )


RUNNING_PYTHON = Target((sys.version_info[0], sys.version_info[1]))

_GENERATOR_AND_COROUTINE_FLAGS = 0x20 | 0x80 | 0x100 | 0x200
"""CO_GENERATOR, CO_COROUTINE, CO_ITERABLE_COROUTINE, and CO_ASYNC_GENERATOR (see the `inspect` module)."""


def _compiled(path: str, text: str) -> types.CodeType:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return compile(text, path, "exec", dont_inherit=True)
    except (SyntaxError, ValueError) as error:
        raise _does_not_compile(error) from error


def _code_objects(code: types.CodeType) -> Iterator[types.CodeType]:
    yield code
    for constant in code.co_consts:
        if isinstance(constant, types.CodeType):
            yield from _code_objects(constant)


def _does_not_compile(error: SyntaxError | ValueError) -> DoesNotCompileError:
    return DoesNotCompileError(
        str(error), getattr(error, "lineno", None), getattr(error, "offset", None)
    )


def _scope_of(table: symtable.SymbolTable) -> CompiledScope:
    return CompiledScope(
        str(table.get_type()),
        table.get_name(),
        table.get_lineno(),
        _parameters_of(table) if isinstance(table, symtable.Function) else (),
        {name: _how_it_is_looked_up(table, name) for name in table.get_identifiers()},
        tuple(_scope_of(child) for child in table.get_children()),
    )


def _parameters_of(function: symtable.Function) -> tuple[str, ...]:
    if sys.version_info < (3, 6):  # get_parameters has another order
        return tuple(
            name for name in function._table.varnames[: len(function.get_parameters())]
        )
    return tuple(function.get_parameters())


def _how_it_is_looked_up(table: symtable.SymbolTable, name: str) -> str:
    """`is_global` is avoided, as it takes every function named "top" for the module."""
    symbol = table.lookup(name)
    if symbol.is_free():
        return "free"
    if symbol.is_declared_global():
        return "declared global"
    if symbol.is_local():
        return "local"
    return "implicit global"
