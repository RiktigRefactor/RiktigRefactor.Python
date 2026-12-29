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

from riktigrefactor.class_namespaces import origin_of_expression, standard_object
from riktigrefactor.compared_strings import READING_ROLES, is_only_compared, reads_of
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_set_from_outside import (
    attribute_may_be_replaced,
    code_that_may_change_a_namespace,
)
from riktigrefactor.objects_given_to_libraries import where_given_to_a_library
from riktigrefactor.protocol import Location
from riktigrefactor.semantics import (
    Symbol,
    SymbolKind,
)
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.workspace import SourceFile

FunctionNode = Union[ast.FunctionDef, ast.AsyncFunctionDef]


@dataclass(frozen=True)
class Reader:
    what: str
    """The subject of a sentence."""
    where: Location


_WORDS_OF_READERS = {
    "__annotate__", "__annotate_func__", "__annotations__", "__signature__", "autospec", "create_autospec",
    "get_annotations", "get_type_hints", "getfullargspec",
}  # fmt: skip
_WORDS_OF_READERS_OF_WHAT_IS_REGISTERED = {"singledispatch", "singledispatchmethod"}
"""They read the annotations only of a function that they are given."""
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
_BUILTINS_THAT_CALL_THEIR_ARGUMENT = {"filter", "map", "max", "min", "sorted"}
_DECORATORS_THAT_DO_NOT_READ = {
    "abc.abstractmethod", "builtins.classmethod", "builtins.property", "builtins.staticmethod",
    "contextlib.asynccontextmanager", "contextlib.contextmanager", "functools.cache", "functools.cached_property",
    "functools.lru_cache", "typing.final", "typing.no_type_check", "typing.overload", "typing.override",
    "warnings.deprecated",
}  # fmt: skip
_DECORATORS_THAT_GIVE_SOMETHING_ELSE = {
    "builtins.property",
    "functools.cached_property",
}
_MARKS_OF_PYTEST = {
    "filterwarnings", "parametrize", "skip", "skipif", "usefixtures", "xfail",
}  # fmt: skip
"""Its own ones. Applying a mark only sets the attribute `pytestmark` of the function, and gives the function back. pytest
gets a test also without a mark, and looks only at the names, kinds and default values of its parameters."""
_NAMES_THAT_MAKE_A_MARK = {
    "__call__", "__getattr__", "MarkDecorator", "mark", "store_mark", "with_args",
}  # fmt: skip
_PYTEST_AND_ITS_MARKS = {
    Symbol(SymbolKind.EXTERNAL, "pytest", (), ""),
    Symbol(SymbolKind.EXTERNAL, "pytest", (), "mark"),
}
_ACCESSORS_OF_A_PROPERTY = {"setter", "getter", "deleter"}
_METHODS_THAT_SIGNATURE_READS_OF_A_CLASS = {"__call__", "__init__", "__new__"}


class AnnotationReaders:
    def __init__(self, context: AnalyzedWorkspace) -> None:
        self.context = context

    # ---- what can read annotations -----------------------------------------------------------------------------

    def code_that_reads_annotations(self) -> Reader | None:
        """The first code of the workspace that may read the annotations of something that it computes."""
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                what = self._why_it_reads(file, node)
                if what is not None:
                    return Reader(what, _location(file, node))
        return None

    def _why_it_reads(self, file: SourceFile, node: ast.AST) -> str | None:
        if isinstance(node, ast.Constant):
            return self._why_the_string_reads(file, node)
        if isinstance(node, ast.Name):
            if node.id in _WORDS_OF_READERS and isinstance(node.ctx, ast.Load):
                return node.id
            is_help = node.id == "help" and self._is_builtin(file, node)
            return "help" if is_help else None
        if isinstance(node, ast.Attribute):
            return node.attr if node.attr in _WORDS_OF_READERS else None
        if isinstance(node, ast.keyword):
            return node.arg if node.arg in _WORDS_OF_READERS else None
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _top(alias.name) not in _STANDARD_MODULES_THAT_READ:
                    continue
                if alias.name != "inspect" or self._inspect_may_read(file, alias):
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

    def _is_builtin(self, file: SourceFile, node: ast.Name) -> bool:
        return any(
            occurrence.symbol.kind is SymbolKind.BUILTIN
            for occurrence in self.context.bindings.module_of_file(
                file.path
            ).occurrences_of_node(node)
        )

    def _inspect_may_read(self, file: SourceFile, alias: ast.alias) -> bool:
        """Some use of the module is not `inspect.isclass` or another member that is known not to read."""
        name = alias.asname or alias.name
        for node in ast.walk(file.tree):
            if isinstance(node, ast.Name) and node.id == name:
                parent = self.context.parents.of(file, node)
                if not (
                    isinstance(parent, ast.Attribute)
                    and parent.attr in _MEMBERS_OF_INSPECT_THAT_DO_NOT_READ
                    and not self._reads_from_callable(file, parent)
                ):
                    return True
        return False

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
                name = getattr(node, "attr", getattr(node, "id", None))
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

    # ---- functions ---------------------------------------------------------------------------------------------

    def why_function_may_be_read(
        self, file: SourceFile, function: FunctionNode, symbol: Symbol
    ) -> Reader | None:
        """What visibly gets the function and may look at its annotations, or None."""
        for decorator in function.decorator_list:
            if not self._is_harmless_decorator(file, decorator):
                return Reader(
                    f"the decorator {file.text_of(decorator)}",
                    file.location_of_node(decorator),
                )
        class_node = self.context.parents.of(file, function)
        is_method = isinstance(class_node, ast.ClassDef)
        if isinstance(class_node, ast.ClassDef):
            found = self._why_method_may_be_read(file, class_node, function)
            if found is not None:
                return found
        code = self.code_that_reads_annotations()
        library = self.module_from_elsewhere()
        use = next(self._uses_as_a_value(file, function, symbol), None)
        reader = code or library or self._dispatch_by_annotation()
        if use is not None and reader is not None:
            return Reader(
                f"{reader.what}, which may get the function by its use as a value,", use
            )
        if is_method and function.name in _METHODS_THAT_SIGNATURE_READS_OF_A_CLASS:
            if code is not None:
                return code
        return None

    def _is_harmless_decorator(self, file: SourceFile, decorator: ast.expr) -> bool:
        if isinstance(decorator, ast.Attribute) and (
            decorator.attr in _ACCESSORS_OF_A_PROPERTY
            and isinstance(decorator.value, ast.Name)
        ):
            return True
        return self._path_of(
            file, decorator
        ) in _DECORATORS_THAT_DO_NOT_READ or self._is_mark_of_pytest(file, decorator)

    def _is_mark_of_pytest(self, file: SourceFile, decorator: ast.expr) -> bool:
        path = self._path_of(file, decorator) or ""
        name = path.rpartition(".")[2]
        return (
            name in _MARKS_OF_PYTEST
            and path == f"pytest.mark.{name}"
            and not (
                isinstance(decorator, ast.Call) and _may_mark_its_argument(decorator)
            )
            and not self._marks_of_pytest_may_be_replaced(name)
            and self.code_that_reads_annotations() is None
        )

    def _marks_of_pytest_may_be_replaced(self, name: str) -> bool:
        return (
            any(
                attribute_may_be_replaced(self.context, one)
                for one in (name, *_NAMES_THAT_MAKE_A_MARK)
            )
            or code_that_may_change_a_namespace(self.context) is not None
            or self._pytest_is_used_as_a_value()
        )

    def _pytest_is_used_as_a_value(self) -> bool:
        """`setattr(pytest, ...)`, `vars(pytest.mark)` or `pytest.__dict__`, and not only `pytest.mark.skip`.

        Every attribute `mark` counts, whatever it belongs to.
        """
        key = "pytest-is-used-as-a-value"
        if key not in self.context.cache:
            self.context.cache[key] = any(
                not self._is_owner_of_a_plain_attribute(file, node)
                for file, node in self._uses_of_pytest()
            )
        return bool(self.context.cache[key])

    def _uses_of_pytest(self) -> Iterator[tuple[SourceFile, ast.AST]]:
        bindings = self.context.bindings
        for use in bindings.occurrences:
            if use.role in READING_ROLES and not _PYTEST_AND_ITS_MARKS.isdisjoint(
                bindings.possible_origins_of(use.symbol)
            ):
                yield self.context.file(use.file), use.node
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                if isinstance(node, ast.Attribute) and node.attr == "mark":
                    yield file, node

    def _is_owner_of_a_plain_attribute(self, file: SourceFile, node: ast.AST) -> bool:
        parent = self.context.parents.of(file, node)
        return (
            isinstance(parent, ast.Attribute)
            and parent.value is node
            and not parent.attr.startswith("__")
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
    ) -> Iterator[Location]:
        """The places where something else than a call may get the function."""
        if any(
            self._path_of(file, decorator) in _DECORATORS_THAT_GIVE_SOMETHING_ELSE
            or isinstance(decorator, ast.Attribute)
            for decorator in function.decorator_list
        ):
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
                yield _location(other, node)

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

    def _why_method_may_be_read(
        self, file: SourceFile, class_node: ast.ClassDef, function: FunctionNode
    ) -> Reader | None:
        found = self._why_class_is_not_known(file, class_node)
        if found is not None:
            return found
        if function.name in ("__init__", "__new__"):
            for other, one in [(file, class_node), *self._classes_below(class_node)]:
                if ast.get_docstring(one) is None and any(
                    self._path_of(other, decorator) == "dataclasses.dataclass"
                    for decorator in one.decorator_list
                ):
                    return Reader(
                        f"@dataclass, which writes the signature into the docstring of {one.name},",
                        other.location_of_node(one),
                    )
        given = where_given_to_a_library(
            self.context, file, class_node, {function.name}
        )
        if given is not None and self.module_from_elsewhere() is not None:
            return Reader(*given)
        return None

    def why_variable_of_class_may_be_read(
        self, file: SourceFile, class_node: ast.ClassDef, name: str
    ) -> Reader | None:
        """What may look at the annotations of the class, or None for a class that only `type` certainly sees.

        Only a class without decorators, bases and subclasses, directly in a module, is accepted.
        """
        where = file.location_of_node(class_node)
        if class_node.decorator_list or class_node.bases or class_node.keywords:
            return Reader(
                f"a decorator, base class, or metaclass of {class_node.name}", where
            )
        if not isinstance(self.context.parents.of(file, class_node), ast.Module):
            return Reader(f"the code around {class_node.name}", where)
        below = next(iter(self._classes_below(class_node)), None)
        if below is not None:
            return Reader(
                f"the subclass {below[1].name}", below[0].location_of_node(below[1])
            )
        found = self.code_that_reads_annotations() or self._code_that_lists_a_class()
        if found is not None:
            return found
        [definition] = self.context.bindings.module_of_file(
            file.path
        ).occurrences_of_node(class_node)
        for use in reads_of(self.context, definition.symbol):
            other = self.context.file(use.file)
            if not self._is_harmless_use_of_a_class(other, use.node):
                return Reader("what gets the class", _location(other, use.node))
        if self.module_from_elsewhere() is not None:
            given = where_given_to_a_library(self.context, file, class_node, {name})
            if given is not None:
                return Reader(*given)
        for statement in class_node.body:
            if not self._is_plain_in_a_class(file, statement):
                return Reader(
                    "what the body of the class runs",
                    file.location_of_node(statement),
                )
        return None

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

    def _code_that_lists_a_class(self) -> Reader | None:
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
                    return Reader(
                        "dataclass"
                        if name == "dataclass"
                        else "code that lists the members of an object",
                        _location(file, node),
                    )
        return None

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

    def _why_class_is_not_known(
        self, file: SourceFile, class_node: ast.ClassDef
    ) -> Reader | None:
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
            if origin is not None and standard_object(origin) is not None:
                continue
            if isinstance(part, ast.Constant) and not is_metaclass:
                continue
            if origin is None or is_metaclass:
                return Reader(unknown, where)
            definition = self._class_named(origin)
            if definition is not None and definition[1] is not class_node:
                found = self._why_class_is_not_known(*definition)
                if found is not None:
                    return found
            elif part not in class_node.decorator_list or (
                origin.kind is not SymbolKind.BINDING
                or self.module_from_elsewhere() is not None
            ):
                return Reader(unknown, where)
        return None

    def _class_named(self, origin: Symbol) -> tuple[SourceFile, ast.ClassDef] | None:
        found = self.context.bindings.binding_occurrences_of(origin)
        if len(found) == 1 and isinstance(found[0].node, ast.ClassDef):
            return self.context.file(found[0].file), found[0].node
        return None

    def _classes_below(
        self, class_node: ast.ClassDef
    ) -> list[tuple[SourceFile, ast.ClassDef]]:
        below: list[tuple[SourceFile, ast.ClassDef]] = []
        classes = [
            (file, node)
            for file in self.context.workspace.files.values()
            for node in ast.walk(file.tree)
            if isinstance(node, ast.ClassDef)
        ]
        found = [class_node]
        while found:
            above = found.pop()
            for file, node in classes:
                is_new = all(node is not one for _, one in below)
                if is_new and self._has_base(file, node, above):
                    below.append((file, node))
                    found.append(node)
        return below

    def _has_base(
        self, file: SourceFile, class_node: ast.ClassDef, wanted: ast.ClassDef
    ) -> bool:
        for base in class_node.bases:
            value = base.value if isinstance(base, ast.Subscript) else base
            origin = origin_of_expression(self.context, file, value)
            definition = None if origin is None else self._class_named(origin)
            if definition is None:
                name = getattr(value, "attr", getattr(value, "id", None))
                if name == wanted.name:
                    return True
            elif definition[1] is wanted:
                return True
        return False


def _may_mark_its_argument(call: ast.Call) -> bool:
    """`pytest.mark.skip(function)` marks that function and gives it back, so then it is the decorator."""
    has_name = any(keyword.arg is not None for keyword in call.keywords)
    if has_name or not (call.args or call.keywords):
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


def _top(module: str) -> str:
    return module.partition(".")[0]


def _location(file: SourceFile, node: ast.AST) -> Location:
    if hasattr(node, "lineno"):
        return file.location_of_node(node)
    return file.location_of_offsets(0, 0)
