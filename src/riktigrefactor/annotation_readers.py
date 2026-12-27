"""Whether something may read the annotations of a function while the program runs.

Annotations change nothing by themselves, but `typing.get_type_hints`, `inspect.signature`, `functools.singledispatch`,
and many libraries choose what to do by them. There is no list of such libraries: whatever is not from the standard
library and gets the function, or an object that has it, may read them.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Union

from riktigrefactor.class_namespaces import origin_of_expression, standard_object
from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    find_dynamic_access,
)
from riktigrefactor.objects_given_to_libraries import where_given_to_a_library
from riktigrefactor.protocol import DynamicAccess, Location
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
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
    needs_dynamic_access: bool = False
    """It can have the function only from code that reaches it by a name or a list of members that it computes."""


_WORDS_OF_READERS = {
    "__annotate__", "__annotate_func__", "__annotations__", "__signature__", "autospec", "create_autospec",
    "get_annotations", "get_type_hints", "getfullargspec",
}  # fmt: skip
_WORDS_OF_READERS_OF_WHAT_IS_REGISTERED = {"singledispatch", "singledispatchmethod"}
"""They read the annotations only of a function that they are given."""
_LISTS_MEMBERS = {"__dict__", "dir", "getmembers", "vars"}
_GETS_A_MEMBER_BY_NAME = {"attrgetter", "getattr", "methodcaller"}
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
_ACCESSORS_OF_A_PROPERTY = {"setter", "getter", "deleter"}
_METHODS_THAT_SIGNATURE_READS_OF_A_CLASS = {"__call__", "__init__", "__new__"}
_ACCESSES_THAT_GIVE_ONE_OBJECT = {
    DynamicAccess.FRAMES,
    DynamicAccess.GETATTR,
    DynamicAccess.LOCALS,
}
"""A library gets that only where the program gives it the result."""
_READING_ROLES = {OccurrenceRole.READ, OccurrenceRole.ATTRIBUTE_READ}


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
        if is_member or (is_dunder and not self._is_only_compared(file, node)):
            return f"the string {value!r}"
        return None

    def _dispatch_by_annotation(self) -> Reader | None:
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                name = getattr(node, "attr", getattr(node, "id", None))
                if name in _WORDS_OF_READERS_OF_WHAT_IS_REGISTERED:
                    return Reader(str(name), _location(file, node))
        return None

    def _members_are_found_by_computed_names(self) -> bool:
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                if getattr(node, "attr", getattr(node, "id", None)) in _LISTS_MEMBERS:
                    return True
                if (
                    isinstance(node, ast.Call)
                    and getattr(node.func, "attr", getattr(node.func, "id", None))
                    in _GETS_A_MEMBER_BY_NAME
                    and not all(isinstance(one, ast.Constant) for one in node.args[1:2])
                ):
                    return True
        return False

    def _is_only_compared(self, file: SourceFile, node: ast.AST) -> bool:
        """The string, or the display that has it, is an operand of `in` or `==`, also by the name of a constant."""
        parent = self.context.parents.of(file, node)
        while isinstance(parent, (ast.Tuple, ast.List, ast.Set)) or (
            isinstance(parent, ast.Call)
            and isinstance(parent.func, ast.Name)
            and parent.func.id == "frozenset"
        ):
            node, parent = parent, self.context.parents.of(file, parent)
        if isinstance(parent, ast.Compare):
            return True
        if not (
            isinstance(parent, ast.Assign)
            and len(parent.targets) == 1
            and isinstance(parent.targets[0], ast.Name)
        ):
            return False
        occurrences = self.context.bindings.module_of_file(
            file.path
        ).occurrences_of_node(parent.targets[0])
        return len(occurrences) == 1 and all(
            isinstance(
                self.context.parents.of(self.context.file(read.file), read.node),
                ast.Compare,
            )
            for read in self._reads_of(occurrences[0].symbol)
        )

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
        self,
        file: SourceFile,
        function: FunctionNode,
        symbol: Symbol,
        allows_dynamic_access: bool,
    ) -> Reader | None:
        """What may look at the annotations of the function, or None when that is ruled out."""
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
        if allows_dynamic_access:
            return None
        if (
            is_method
            and code is not None
            and self._members_are_found_by_computed_names()
        ):
            return replace(code, needs_dynamic_access=True)
        return self._reader_by_dynamic_access(file, function, symbol, code, library)

    def _reader_by_dynamic_access(
        self,
        file: SourceFile,
        function: FunctionNode,
        symbol: Symbol,
        code: Reader | None,
        library: Reader | None,
    ) -> Reader | None:
        looked_for = symbol
        if isinstance(self.context.parents.of(file, function), ast.ClassDef):
            looked_for = Symbol(SymbolKind.ATTRIBUTE, "", (), function.name)
        for access, description, where in find_dynamic_access(
            self.context, [looked_for]
        ):
            what: str | None = None
            if access is DynamicAccess.EVAL:
                what = description
            elif code is not None:
                what = f"{code.what}, which may get the function by {description},"
                where = code.where
            elif library is not None and access not in _ACCESSES_THAT_GIVE_ONE_OBJECT:
                what = f"{library.what}, which may get the function by {description},"
            if what is not None:
                return Reader(what, where or file.location_of_node(function), True)
        return None

    def _is_harmless_decorator(self, file: SourceFile, decorator: ast.expr) -> bool:
        if isinstance(decorator, ast.Attribute) and (
            decorator.attr in _ACCESSORS_OF_A_PROPERTY
            and isinstance(decorator.value, ast.Name)
        ):
            return True
        return self._path_of(file, decorator) in _DECORATORS_THAT_DO_NOT_READ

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
            (self.context.file(read.file), read.node) for read in self._reads_of(symbol)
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

    def _reads_of(self, symbol: Symbol) -> Iterator[Occurrence]:
        for occurrence in self.context.bindings.occurrences_with_origin(symbol):
            if occurrence.role in _READING_ROLES:
                yield occurrence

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

    # ---- modules -----------------------------------------------------------------------------------------------

    def why_module_may_be_read(self, file: SourceFile) -> Reader | None:
        """What may see that the module has annotations of its variables: also a list of its names has `__annotations__`."""
        code = self.code_that_reads_annotations()
        if code is not None:
            return code
        annotations = Symbol(SymbolKind.BINDING, file.module_key, (), "__annotations__")
        for _, description, where in find_dynamic_access(
            self.context, [annotations], also_when_only_seen=True
        ):
            return Reader(description, where or file.location_of_offsets(0, 0), True)
        return None


def _top(module: str) -> str:
    return module.partition(".")[0]


def _location(file: SourceFile, node: ast.AST) -> Location:
    if hasattr(node, "lineno"):
        return file.location_of_node(node)
    return file.location_of_offsets(0, 0)
