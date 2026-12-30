"""Whether something may read the annotations of a function while the program runs.

Annotations change nothing by themselves, but `typing.get_type_hints`, `inspect.signature`, `functools.singledispatch`,
and many libraries choose what to do by them. There is no list of such libraries: whatever is not from the standard
library and gets the function, or an object that has it, may read them.

Code that reaches the function only by a name that it computes, by `eval`, or through a frame is not looked for: see
docs/limitations.md.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Union

from riktigrefactor.class_families import class_named, classes_below
from riktigrefactor.class_namespaces import origin_of_expression, standard_object
from riktigrefactor.compared_strings import is_only_compared, reads_of
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.objects_given_to_libraries import where_given_to_a_library
from riktigrefactor.own_scope import FUNCTIONS
from riktigrefactor.protocol import Location
from riktigrefactor.semantics import (
    Symbol,
    SymbolKind,
)
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.uses_of_paths import SuspectPaths
from riktigrefactor.workspace import SourceFile

FunctionNode = Union[ast.FunctionDef, ast.AsyncFunctionDef]


@dataclass(frozen=True)
class Reader:
    what: str
    """The subject of a sentence."""
    where: Location
    certainly_uses_the_types: bool = False
    """The workspace visibly gives it this very function, class, or module, and it exists to use the types, so
    `allowAnnotationReaders` does not lift its refusal."""


_WORDS_OF_READERS = {
    "__annotate__", "__annotate_func__", "__annotations__", "__signature__", "autospec", "create_autospec",
    "get_annotations", "get_type_hints", "getfullargspec",
}  # fmt: skip
_WORDS_OF_READERS_OF_WHAT_IS_REGISTERED = {"singledispatch", "singledispatchmethod"}
"""They read the annotations only of a function that they are given."""
_NAMES_OF_THE_ANNOTATIONS = {"__annotate__", "__annotate_func__", "__annotations__"}
_WHAT_EXISTS_TO_USE_THE_TYPES = {
    "dataclass", "get_annotations", "get_type_hints", "singledispatch", "singledispatchmethod",
}  # fmt: skip
"""`inspect.signature` is not among them: most code uses it for the names and default values of the parameters."""
_BASES_THAT_MAKE_FIELDS = {"NamedTuple", "TypedDict"}
_READER_IN_AN_EXAMPLE = re.compile(
    rf">>>.*\b({'|'.join(sorted(_WORDS_OF_READERS))}|signature|help)\b"
)
_STANDARD_MODULES_THAT_READ = {
    "annotationlib", "idlelib", "inspect", "pydoc", "rlcompleter", "turtle", "xmlrpc",
}  # fmt: skip
"""Those that read the annotations of what they are given; `typing`, `dataclasses`, `functools`, and `unittest.mock` do that
only by names that are among the words, or for the variables of a class."""
_MEMBERS_OF_INSPECT_THAT_DO_NOT_READ = {
    "Parameter", "Signature", "cleandoc", "currentframe", "getdoc", "getfile", "getmodule", "getmro", "getsource",
    "getsourcefile", "getsourcelines", "isabstract", "isasyncgenfunction", "isbuiltin", "isclass", "iscoroutine",
    "iscoroutinefunction", "isfunction", "isgenerator", "isgeneratorfunction", "ismethod", "ismodule", "isroutine",
    "stack", "unwrap",
}  # fmt: skip
_HELP = SuspectPaths("builtins.help")
_INSPECT = SuspectPaths("inspect")
_DATACLASS = SuspectPaths("dataclasses.dataclass")
_BUILTINS_THAT_CALL_THEIR_ARGUMENT = {"filter", "map", "max", "min", "sorted"}
_DECORATORS_THAT_DO_NOT_READ = {
    "abc.abstractmethod", "builtins.classmethod", "builtins.property", "builtins.staticmethod",
    "contextlib.asynccontextmanager", "contextlib.contextmanager", "functools.cache", "functools.cached_property",
    "functools.lru_cache", "typing.final", "typing.no_type_check", "typing.overload", "typing.override",
    "warnings.deprecated",
}  # fmt: skip
_ATTRIBUTE_OF_A_PROPERTY_WITH_ITS_FUNCTION = {
    "builtins.property": "fget",
    "functools.cached_property": "func",
}
_MARKS_OF_PYTEST = {
    "filterwarnings", "parametrize", "skip", "skipif", "usefixtures", "xfail",
}  # fmt: skip
"""Its own ones. Applying a mark only sets the attribute `pytestmark` of the function, and gives the function back. pytest
gets a test also without a mark, and looks only at the names, kinds and default values of its parameters."""
_ACCESSORS_OF_A_PROPERTY = {"setter": "fset", "getter": "fget", "deleter": "fdel"}
"""With the attribute of the property that holds the function that each is given."""
_METHODS_THAT_SIGNATURE_READS_OF_A_CLASS = {"__call__", "__init__", "__new__"}


class AnnotationReaders:
    def __init__(self, context: AnalyzedWorkspace) -> None:
        self.context = context

    # ---- what can read annotations -----------------------------------------------------------------------------

    def code_that_reads_annotations(self) -> Reader | None:
        """The first code of the workspace that may read the annotations of something that it computes."""
        return next(self._all_code_that_reads_annotations(), None)

    def _all_code_that_reads_annotations(self) -> Iterator[Reader]:
        for file, node, what in self._reading_nodes():
            yield Reader(what, _location(file, node))

    def _reading_nodes(self) -> Iterator[tuple[SourceFile, ast.AST, str]]:
        readers = self._readers_under_any_name()
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                what = readers.get(id(node)) or self._why_it_reads(file, node)
                if what is not None:
                    yield file, node, what

    def _readers_under_any_name(self) -> dict[int, str]:
        """What each reads, by the identity of its node."""
        meanings = self.context.bindings.meanings
        uses = [
            *meanings.uses_of(_HELP),
            *(
                use
                for use in meanings.uses_of(_INSPECT)
                if self._inspect_may_read(use.file, use.node)
            ),
        ]
        return {id(use.node): use.description for use in uses}

    def _why_it_reads(self, file: SourceFile, node: ast.AST) -> str | None:
        if isinstance(node, ast.Constant):
            return self._why_the_string_reads(file, node)
        if isinstance(node, ast.Name):
            is_read = isinstance(node.ctx, ast.Load)
            return node.id if is_read and node.id in _WORDS_OF_READERS else None
        if isinstance(node, ast.Attribute):
            return node.attr if node.attr in _WORDS_OF_READERS else None
        if isinstance(node, ast.keyword):
            return node.arg if node.arg in _WORDS_OF_READERS else None
        if isinstance(node, ast.Import):
            for alias in node.names:
                is_reader = _top(alias.name) in _STANDARD_MODULES_THAT_READ
                if is_reader and alias.name != "inspect":
                    return alias.name
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            for alias in node.names:
                if alias.name in _WORDS_OF_READERS:
                    return alias.name
                is_harmless = (
                    node.module == "inspect"
                    and alias.name in _MEMBERS_OF_INSPECT_THAT_DO_NOT_READ
                )
                if (
                    _top(node.module or "") in _STANDARD_MODULES_THAT_READ
                    and not is_harmless
                ):
                    return f"{node.module}.{alias.name}"
        return None

    def _inspect_may_read(self, file: SourceFile, module: ast.AST) -> bool:
        """The use of the module is not `inspect.isclass` or another member that is known not to read."""
        parent = self.context.parents.of(file, module)
        return not (
            isinstance(parent, ast.Attribute)
            and parent.attr in _MEMBERS_OF_INSPECT_THAT_DO_NOT_READ
            and not self._reads_from_callable(file, parent)
        )

    def _reads_from_callable(self, file: SourceFile, member: ast.Attribute) -> bool:
        parent = self.context.parents.of(file, member)
        return isinstance(parent, ast.Attribute) and parent.attr == "from_callable"

    def _why_the_string_reads(self, file: SourceFile, node: ast.Constant) -> str | None:
        value = node.value
        if not isinstance(value, str):
            return None
        if _READER_IN_AN_EXAMPLE.search(value):
            return "an example in a string"
        is_dunder = value.startswith("__") and value in _WORDS_OF_READERS
        is_member = value in _WORDS_OF_READERS and isinstance(
            self.context.parents.of(file, node), ast.Call
        )
        if is_member or (is_dunder and not is_only_compared(self.context, file, node)):
            return f"the string {value!r}"
        return None

    def _dispatch_by_annotation(self) -> Reader | None:
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                names = [getattr(node, "attr", getattr(node, "id", None))]
                if isinstance(node, ast.ImportFrom):
                    names = [alias.name for alias in node.names]
                for name in names:
                    if name in _WORDS_OF_READERS_OF_WHAT_IS_REGISTERED:
                        return Reader(str(name), _location(file, node))
        return None

    def module_from_elsewhere(self) -> Reader | None:
        """The first import of a module that is neither in the workspace nor in the standard library."""
        own = {_top(name) for name in self.context.workspace.modules}
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                names: list[str] = []
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    names = [node.module or ""]
                for name in names:
                    if _top(name) not in own and _top(name) not in (
                        STANDARD_LIBRARY_MODULES
                    ):
                        return Reader(
                            f"the library {_top(name)}", file.location_of_node(node)
                        )
        return None

    # ---- what certainly uses the types -------------------------------------------------------------------------

    def _exists_to_use_types(self, file: SourceFile, callee: ast.expr) -> bool:
        while isinstance(callee, ast.Call):  # `dataclass(frozen=True)`
            callee = callee.func
        name, path = _last_name(callee), self._path_of(file, callee)
        if not {name, _last_part(path)}.isdisjoint(_WHAT_EXISTS_TO_USE_THE_TYPES):
            return True
        return (
            name == "register"
            and path is None
            and self._dispatch_by_annotation() is not None
        )

    def _what_uses_the_types_of(self, file: SourceFile, node: ast.AST) -> str | None:
        """What certainly uses the types of the function or class that the node gives it."""
        parent = self.context.parents.of(file, node)
        if isinstance(parent, ast.Attribute):
            return parent.attr if parent.attr in _NAMES_OF_THE_ANNOTATIONS else None
        if isinstance(parent, ast.keyword):
            parent = self.context.parents.of(file, parent)
        if not isinstance(parent, ast.Call) or parent.func is node:
            return None
        gets_them_by_name = any(
            isinstance(argument, ast.Constant)
            and argument.value in _NAMES_OF_THE_ANNOTATIONS
            for argument in parent.args
        )
        if gets_them_by_name or self._exists_to_use_types(file, parent.func):
            return file.text_of(parent.func)
        return None

    def _reads_those_of_module(
        self, file: SourceFile, node: ast.AST, module: SourceFile
    ) -> bool:
        if isinstance(node, ast.Name) and node.id in _NAMES_OF_THE_ANNOTATIONS:
            return file is module and self._class_whose_body_runs(file, node) is None
        parent = self.context.parents.of(file, node)
        given: list[ast.expr] = []
        if isinstance(node, ast.Attribute) and node.attr in _NAMES_OF_THE_ANNOTATIONS:
            given = [node.value]
        elif isinstance(parent, ast.Call) and parent.func is node:
            if self._exists_to_use_types(file, parent.func):
                given = [*parent.args, *(keyword.value for keyword in parent.keywords)]
        return any(
            origin is not None
            and origin.kind is SymbolKind.MODULE
            and origin.module == module.module_key
            for origin in (
                origin_of_expression(self.context, file, one) for one in given
            )
        )

    def _class_whose_body_runs(
        self, file: SourceFile, node: ast.AST
    ) -> ast.ClassDef | None:
        """The class whose namespace the node sees, and not only that of the module."""
        parent = self.context.parents.of(file, node)
        while parent is not None and not isinstance(parent, (*FUNCTIONS, ast.Lambda)):
            if isinstance(parent, ast.ClassDef):
                return parent
            parent = self.context.parents.of(file, parent)
        return None

    # ---- modules -----------------------------------------------------------------------------------------------

    def readers_of_module(self, module: SourceFile) -> Iterator[Reader]:
        """What may look at the annotations of the variables of the module."""
        for file, node, what in self._reading_nodes():
            yield Reader(
                what,
                _location(file, node),
                self._reads_those_of_module(file, node, module),
            )

    # ---- functions ---------------------------------------------------------------------------------------------

    def readers_of_function(
        self, file: SourceFile, function: FunctionNode, symbol: Symbol
    ) -> Iterator[Reader]:
        """What visibly gets the function and may look at its annotations.

        For a use of the function as a value, that is one of all that may read annotations. Of the places where a library
        gets an object of its class, only the first is found.
        """
        for decorator in function.decorator_list:
            if not self._is_harmless_decorator(file, decorator):
                yield Reader(
                    f"the decorator {file.text_of(decorator)}",
                    file.location_of_node(decorator),
                    self._exists_to_use_types(file, decorator),
                )
        class_node = self.context.parents.of(file, function)
        is_method = isinstance(class_node, ast.ClassDef)
        if isinstance(class_node, ast.ClassDef):
            yield from self._readers_of_method(file, class_node, function)
        reader = (
            self.code_that_reads_annotations()
            or self.module_from_elsewhere()
            or self._dispatch_by_annotation()
        )
        if reader is not None:
            for other, use in self._uses_as_a_value(file, function, symbol):
                user = None
                if not self._is_of_another_property(file, function, use):
                    user = self._what_uses_the_types_of(other, use)
                yield Reader(
                    user
                    or f"{reader.what.rstrip(',')}, which may get the function by its use as a value,",
                    _location(other, use),
                    user is not None,
                )
        if is_method and function.name in _METHODS_THAT_SIGNATURE_READS_OF_A_CLASS:
            yield from self._all_code_that_reads_annotations()

    def _is_harmless_decorator(self, file: SourceFile, decorator: ast.expr) -> bool:
        return (
            self._path_of(file, decorator) in _DECORATORS_THAT_DO_NOT_READ
            or self._is_accessor_of_a_property(file, decorator)
            or self._is_mark_of_pytest(file, decorator)
        )

    def _is_accessor_of_a_property(self, file: SourceFile, decorator: ast.expr) -> bool:
        """`@name.setter`, where every statement that binds `name` certainly makes a property."""
        if not (
            isinstance(decorator, ast.Attribute)
            and decorator.attr in _ACCESSORS_OF_A_PROPERTY
            and isinstance(decorator.value, ast.Name)
        ):
            return False
        origin = origin_of_expression(self.context, file, decorator.value)
        if origin is None:
            return False
        bindings = self.context.bindings.binding_occurrences_of(origin)
        return bool(bindings) and all(
            self._makes_a_property(
                self.context.file(binding.file), binding.node, origin
            )
            for binding in bindings
        )

    def _makes_a_property(
        self, file: SourceFile, function: ast.AST, symbol: Symbol
    ) -> bool:
        if not isinstance(function, ast.FunctionDef) or not function.decorator_list:
            return False
        outermost = function.decorator_list[0]
        if self._path_of(file, outermost) == "builtins.property":
            return True
        return (
            isinstance(outermost, ast.Attribute)
            and outermost.attr in _ACCESSORS_OF_A_PROPERTY
            and origin_of_expression(self.context, file, outermost.value) == symbol
        )

    def _is_mark_of_pytest(self, file: SourceFile, decorator: ast.expr) -> bool:
        path = self._path_of(file, decorator) or ""
        name = path.rpartition(".")[2]
        return (
            name in _MARKS_OF_PYTEST
            and path == f"pytest.mark.{name}"
            and not (
                isinstance(decorator, ast.Call) and _may_mark_its_argument(decorator)
            )
            and self.code_that_reads_annotations() is None
        )

    def _path_of(self, file: SourceFile, node: ast.expr) -> str | None:
        """`typing.final`, also for a call such as `typing.final()`, for a name of the standard library."""
        callee = node.func if isinstance(node, ast.Call) else node
        origin = origin_of_expression(self.context, file, callee)
        if origin is None:
            return None
        if origin.kind is SymbolKind.BUILTIN:
            return f"builtins.{origin.name}"
        return (
            f"{origin.module}.{origin.name}"
            if origin.kind is SymbolKind.EXTERNAL
            else None
        )

    def _uses_as_a_value(
        self, file: SourceFile, function: FunctionNode, symbol: Symbol
    ) -> Iterator[tuple[SourceFile, ast.AST]]:
        """The places where something else than a call may get the function."""
        attributes = self._attributes_of_properties_with(file, function)
        if attributes:
            yield from self._reads_of_functions_of_properties(attributes)
            return
        used = [
            (self.context.file(read.file), read.node)
            for read in reads_of(self.context, symbol)
        ]
        if isinstance(self.context.parents.of(file, function), ast.ClassDef):
            used += [
                (other, node)
                for other in self.context.workspace.files.values()
                for node in ast.walk(other.tree)
                if isinstance(node, ast.Attribute)
                and node.attr == function.name
                and isinstance(node.ctx, ast.Load)
            ]
        for other, node in used:
            if not self._is_only_called(other, node):
                yield other, node

    def _attributes_of_properties_with(
        self, file: SourceFile, function: FunctionNode
    ) -> set[str]:
        """`fget`, `fset`, `fdel` or `func`, by which a property gives the function; none when it is in no property."""
        attributes = set()
        for decorator in function.decorator_list:
            path = self._path_of(file, decorator) or ""
            if path in _ATTRIBUTE_OF_A_PROPERTY_WITH_ITS_FUNCTION:
                attributes.add(_ATTRIBUTE_OF_A_PROPERTY_WITH_ITS_FUNCTION[path])
            elif isinstance(
                decorator, ast.Attribute
            ) and self._is_accessor_of_a_property(file, decorator):
                attributes.add(_ACCESSORS_OF_A_PROPERTY[decorator.attr])
        return attributes

    def _reads_of_functions_of_properties(
        self, attributes: set[str]
    ) -> Iterator[tuple[SourceFile, ast.AST]]:
        """`Order.total.fget` and `getattr(Order.total, "fget")`, of any object, as a variable may hold the property."""
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                is_read = (
                    isinstance(node, ast.Attribute)
                    and node.attr in attributes
                    and isinstance(node.ctx, ast.Load)
                    and not self._is_only_called(file, node)
                )
                is_name_of_it = (
                    isinstance(node, ast.Constant)
                    and node.value in attributes
                    and isinstance(self.context.parents.of(file, node), ast.Call)
                )
                if is_read or is_name_of_it:
                    yield file, node

    def _is_of_another_property(
        self, file: SourceFile, function: FunctionNode, use: ast.AST
    ) -> bool:
        """`Order.price.fget` may give the function `total` only where `price` is another name for it."""
        return (
            isinstance(use, ast.Attribute)
            and use.attr in self._attributes_of_properties_with(file, function)
            and _last_name(use.value) != function.name
        )

    def _is_only_called(self, file: SourceFile, node: ast.AST) -> bool:
        parent = self.context.parents.of(file, node)
        if isinstance(parent, ast.Call) and parent.func is node:
            return True
        if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return node in parent.decorator_list
        if isinstance(parent, ast.keyword) and parent.arg == "key":
            parent = self.context.parents.of(file, parent)
        if not isinstance(parent, ast.Call):
            return False
        origin = origin_of_expression(self.context, file, parent.func)
        return (
            origin is not None
            and origin.kind is SymbolKind.BUILTIN
            and origin.name in _BUILTINS_THAT_CALL_THEIR_ARGUMENT
        )

    # ---- classes -----------------------------------------------------------------------------------------------

    def _readers_of_method(
        self, file: SourceFile, class_node: ast.ClassDef, function: FunctionNode
    ) -> Iterator[Reader]:
        yield from self._unknown_makers_of_class(file, class_node)
        if function.name in ("__init__", "__new__"):
            yield from self._dataclasses_that_show_the_signature(file, class_node)
        given = where_given_to_a_library(
            self.context, file, class_node, {function.name}
        )
        if given is not None and self.module_from_elsewhere() is not None:
            yield Reader(*given)

    def _dataclasses_that_show_the_signature(
        self, file: SourceFile, class_node: ast.ClassDef
    ) -> Iterator[Reader]:
        """`@dataclass` writes the signature into the docstring of a class that has none."""
        without_docstring = [
            (other, one)
            for other, one in [
                (file, class_node),
                *classes_below(self.context, class_node),
            ]
            if ast.get_docstring(one) is None
        ]
        for use in self.context.bindings.meanings.uses_of(_DATACLASS):
            decorator = use.call or use.node
            parent = self.context.parents.of(use.file, decorator)
            is_decorator = (
                isinstance(parent, ast.ClassDef) and decorator in parent.decorator_list
            )
            if not is_decorator and without_docstring:
                yield Reader(
                    f"{use.description.rstrip(',')}, which may write the signature into the docstring of "
                    f"{class_node.name} or a subclass,",
                    use.location,
                )
            for other, one in without_docstring:
                if parent is one:
                    yield Reader(
                        f"@dataclass, which writes the signature into the docstring of {one.name},",
                        other.location_of_node(one),
                    )

    def readers_of_variable_of_class(
        self, file: SourceFile, class_node: ast.ClassDef, name: str
    ) -> Iterator[Reader]:
        """What may look at the annotations of the class: nothing for a class that only `type` certainly sees.

        Only a class without decorators, bases and subclasses, directly in a module, is accepted.
        """
        where = file.location_of_node(class_node)
        if class_node.decorator_list or class_node.bases or class_node.keywords:
            yield Reader(
                f"a decorator, base class, or metaclass of {class_node.name}",
                where,
                self._makes_fields(file, class_node),
            )
        if not isinstance(self.context.parents.of(file, class_node), ast.Module):
            yield Reader(f"the code around {class_node.name}", where)
        for other, below in classes_below(self.context, class_node):
            yield Reader(
                f"{below.name}, which is or may be a subclass of {class_node.name},",
                other.location_of_node(below),
            )
        for other, node, what in self._reading_nodes():
            is_of_the_class = (
                isinstance(node, ast.Name)
                and node.id in _NAMES_OF_THE_ANNOTATIONS
                and self._class_whose_body_runs(other, node) is class_node
            )
            yield Reader(what, _location(other, node), is_of_the_class)
        yield from self._code_that_lists_a_class()
        [definition] = self.context.bindings.module_of_file(
            file.path
        ).occurrences_of_node(class_node)
        for use in reads_of(self.context, definition.symbol):
            other = self.context.file(use.file)
            if not self._is_harmless_use_of_a_class(other, use.node):
                user = self._what_uses_the_types_of(other, use.node)
                yield Reader(
                    user or "what gets the class",
                    _location(other, use.node),
                    user is not None,
                )
        if self.module_from_elsewhere() is not None:
            given = where_given_to_a_library(self.context, file, class_node, {name})
            if given is not None:
                yield Reader(*given)
        for statement in class_node.body:
            if not self._is_plain_in_a_class(file, statement):
                yield Reader(
                    "what the body of the class runs",
                    file.location_of_node(statement),
                )

    def _makes_fields(self, file: SourceFile, class_node: ast.ClassDef) -> bool:
        """The variables of the class are certainly fields, as for @dataclass."""
        return any(
            self._exists_to_use_types(file, decorator)
            for decorator in class_node.decorator_list
        ) or self._has_a_base_that_makes_fields(file, class_node)

    def _has_a_base_that_makes_fields(
        self, file: SourceFile, class_node: ast.ClassDef
    ) -> bool:
        for base in class_node.bases:
            origin = origin_of_expression(self.context, file, base)
            names = {_last_name(base), _last_part(self._path_of(file, base))}
            if not names.isdisjoint(_BASES_THAT_MAKE_FIELDS):
                return True
            definition = None if origin is None else class_named(self.context, origin)
            if definition is not None and definition[1] is not class_node:
                if self._has_a_base_that_makes_fields(*definition):
                    return True
        return False

    def _is_plain_in_a_class(self, file: SourceFile, statement: ast.stmt) -> bool:
        """It runs no code that sees the namespace of the class, and gives the class no object whose `__set_name__`
        gets it.
        """
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defaults = [*statement.args.defaults, *statement.args.kw_defaults]
            return all(
                self._is_harmless_decorator(file, decorator)
                for decorator in statement.decorator_list
            ) and all(
                default is None
                or isinstance(default, ast.Name)
                or _is_plain_value(default)
                for default in defaults
            )
        if isinstance(statement, (ast.Assign, ast.AnnAssign)):
            return statement.value is None or _is_plain_value(statement.value)
        return isinstance(statement, ast.Pass) or (
            isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Constant)
        )

    def _code_that_lists_a_class(self) -> Iterator[Reader]:
        """`dataclass(cls)`, and `vars(cls)` or `cls.__dict__`, whatever they are given besides `self`."""
        for file in self.context.workspace.files.values():
            decorators = {
                id(decorator.func if isinstance(decorator, ast.Call) else decorator)
                for node in ast.walk(file.tree)
                if isinstance(node, ast.ClassDef)
                for decorator in node.decorator_list
            }
            for node in ast.walk(file.tree):
                name = getattr(node, "attr", getattr(node, "id", None))
                is_text = isinstance(node, ast.Constant) and node.value in (
                    "dataclass",
                    "__dict__",
                )
                if (
                    is_text
                    or (name == "dataclass" and id(node) not in decorators)
                    or (
                        name in ("__dict__", "vars")
                        and not self._is_of_self(file, node)
                    )
                ):
                    yield Reader(
                        "dataclass"
                        if name == "dataclass"
                        else "code that lists the members of an object",
                        _location(file, node),
                    )

    def _is_of_self(self, file: SourceFile, node: ast.AST) -> bool:
        """`self.__dict__` or `vars(self)`."""
        owner: ast.AST | None = None
        if isinstance(node, ast.Attribute):
            owner = node.value
        else:
            call = self.context.parents.of(file, node)
            if isinstance(call, ast.Call) and call.func is node and call.args:
                owner = call.args[0]
        return isinstance(owner, ast.Name) and owner.id == "self"

    def _is_harmless_use_of_a_class(self, file: SourceFile, node: ast.AST) -> bool:
        parent = self.context.parents.of(file, node)
        if isinstance(parent, ast.Attribute):
            return not parent.attr.startswith("__")
        if isinstance(parent, ast.Call):
            origin = origin_of_expression(self.context, file, parent.func)
            return parent.func is node or (
                origin is not None
                and origin.kind is SymbolKind.BUILTIN
                and origin.name in ("isinstance", "issubclass")
            )
        return isinstance(parent, (ast.arg, ast.AnnAssign)) or (
            isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef))
            and parent.returns is node
        )

    def _unknown_makers_of_class(
        self, file: SourceFile, class_node: ast.ClassDef
    ) -> Iterator[Reader]:
        """Something that is not from the workspace or the standard library, or a metaclass, sees the class being made."""
        for part in [
            *class_node.decorator_list,
            *class_node.bases,
            *(keyword.value for keyword in class_node.keywords),
        ]:
            value = part.func if isinstance(part, ast.Call) else part
            value = value.value if isinstance(value, ast.Subscript) else value
            origin = origin_of_expression(self.context, file, value)
            unknown = f"{file.text_of(part)}, which makes or changes {class_node.name},"
            where = file.location_of_node(part)
            is_metaclass = any(
                keyword.value is part and keyword.arg in (None, "metaclass")
                for keyword in class_node.keywords
            )
            if origin is not None and standard_object(self.context, origin) is not None:
                continue
            if isinstance(part, ast.Constant) and not is_metaclass:
                continue
            if origin is None or is_metaclass:
                yield Reader(unknown, where)
                continue
            definition = class_named(self.context, origin)
            if definition is not None and definition[1] is not class_node:
                yield from self._unknown_makers_of_class(*definition)
            elif part not in class_node.decorator_list or (
                origin.kind is not SymbolKind.BINDING
                or self.module_from_elsewhere() is not None
            ):
                yield Reader(unknown, where)


def _may_mark_its_argument(call: ast.Call) -> bool:
    """`pytest.mark.skip(function)` marks that function and gives it back, so then it is the decorator."""
    has_name = any(keyword.arg is not None for keyword in call.keywords)
    if has_name or not call.args:
        return False
    if any(isinstance(argument, ast.Starred) for argument in call.args):
        return True
    return len(call.args) < 2 and not isinstance(call.args[0], ast.Constant)


def _is_plain_value(value: ast.expr) -> bool:
    if isinstance(value, ast.Dict):
        return all(
            item is not None and _is_plain_value(item)
            for item in [*value.keys, *value.values]
        )
    if isinstance(value, (ast.List, ast.Set, ast.Tuple)):
        return all(_is_plain_value(item) for item in value.elts)
    return isinstance(value, ast.Constant)


def _last_name(node: ast.AST) -> str | None:
    """`dataclass` for `dataclasses.dataclass`."""
    return getattr(node, "attr", getattr(node, "id", None))


def _last_part(path: str | None) -> str:
    return (path or "").rpartition(".")[2]


def _top(module: str) -> str:
    return module.partition(".")[0]


def _location(file: SourceFile, node: ast.AST) -> Location:
    if hasattr(node, "lineno"):
        return file.location_of_node(node)
    return file.location_of_offsets(0, 0)
