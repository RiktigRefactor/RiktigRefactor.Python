"""Extract Object from Arguments (Introduce Parameter Object): groups parameters into a new frozen dataclass.

The specification's refactorings/extract-object-from-arguments.md, narrowed; see docs/extract-object-from-arguments.md.
"""

from __future__ import annotations

import argparse
import ast
import builtins
import copy
import importlib.util
import inspect
import keyword
import re
import unicodedata
from collections.abc import Container, Iterator
from dataclasses import dataclass

from riktigrefactor import syntax_trees
from riktigrefactor.closed_classes import (
    class_whose_self_is,
    symbol_of_class,
    uses_of_class_other_than_calls,
    why_a_class_may_have_unseen_subclasses,
    why_class_definition_is_not_closed,
)
from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    find_uses_of_the_spelling_outside_the_binding_model,
)
from riktigrefactor.field_annotations import can_annotate_a_field
from riktigrefactor.function_uses import only_describes_the_function
from riktigrefactor.imports_of_another_file import check_no_import_only_may_mean
from riktigrefactor.instance_attributes import find_dynamic_attribute_access
from riktigrefactor.members_with_a_role import (
    check_function_has_no_role,
    check_has_no_role,
    role_of_global,
    role_of_method,
)
from riktigrefactor.module_import_effects import (
    imports_that_may_reach_by_another_module_name,
)
from riktigrefactor.names_in_strings import (
    find_access_by_spelling,
    global_may_be_rebound,
)
from riktigrefactor.names_set_from_outside import (
    why_new_global_is_used_elsewhere,
    why_unspelled_global_may_be_set,
)
from riktigrefactor.protocol import (
    PARAMETERS_OPTION,
    ExtractObjectFromArgumentsRequest,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    experimental_refactoring,
    parameter_object_options_from,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.source_files import parts_of
from riktigrefactor.source_statements import newline_of, statement_fills_its_lines
from riktigrefactor.spelled_names import is_spelled_nowhere
from riktigrefactor.verification import verify_edits
from riktigrefactor.visible_outside import warnings_about
from riktigrefactor.workspace import SourceFile, Workspace


class ExtractObjectFromArgumentsCodes:
    """The refusal codes of Extract Object from Arguments (see refusal-codes.md)."""

    NOT_A_MODULE_FUNCTION = "not-a-module-function"
    CLASS_NOT_CLOSED = "class-not-closed"
    PARAMETERS_NOT_GROUPABLE = "parameters-not-groupable"
    BODY_REBINDS_PARAMETER = "body-rebinds-parameter"
    CALL_NOT_CONVERTIBLE = "call-not-convertible"
    NAME_ALREADY_USED = "name-already-used"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"


PYTHON_HAS_DATACLASSES = importlib.util.find_spec("dataclasses") is not None
"""Python 3.6 has them only when the package `dataclasses` is installed."""

_OPAQUE_STRING_NODES = tuple(
    getattr(ast, name) for name in ("JoinedStr", "TemplateStr") if hasattr(ast, name)
)
_ANNOTATIONS_THAT_DATACLASS_TREATS_SPECIALLY = re.compile(r"ClassVar|InitVar|KW_ONLY")


@dataclass
class _Call:
    file: SourceFile
    node: ast.Call
    first_grouped: ast.expr | ast.keyword
    last_grouped: ast.expr | ast.keyword
    passes_a_keyword: bool
    module_qualifier: str | None
    """The text of `m` when the call is `m.function(...)`, so the new type is `m.TypeName`."""


@dataclass
class _ImportToExtend:
    """A `from m import function` (or of a module that re-exports it) that is to import the new type too."""

    file: SourceFile
    statement: ast.ImportFrom
    function_name: str
    """The name the statement binds the function to."""
    new_symbol: Symbol


@experimental_refactoring
def extract_object_from_arguments(
    request: ExtractObjectFromArgumentsRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    return _Grouping(request, workspace).run()


class _Grouping:
    def __init__(
        self, request: ExtractObjectFromArgumentsRequest, workspace: Workspace
    ) -> None:
        self.workspace = workspace
        self.context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
        self.bindings = self.context.bindings
        self.file: SourceFile = workspace.file(request.file)
        self.names = list(request.parameters)
        self.type_name = request.type_name
        self.parameter_name = (
            request.parameter_name
            or re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", self.type_name).lower()
        )
        self.function, self.symbol, self.class_node = self._function_at(
            self.file.offset_of_position(request.position)
        )
        self.location = self.file.location_of_node(self.function)
        self.newline = newline_of(self.file.text)
        self.statement_to_precede = (
            self.function if self.class_node is None else self.class_node
        )
        """The module-level statement that the new class goes right before."""
        self.called_symbol = self.symbol
        """What calls name: the function, or the class for `__init__`."""
        if self.class_node is not None and self.function.name == "__init__":
            self.called_symbol = symbol_of_class(
                self.context, self.file, self.class_node
            )
        self.receiver_count = 0 if self.class_node is None else 1
        """How many leading parameters the calls do not pass: `self`, for a method."""

    def refuse(self, code: str, message: str) -> RefusalError:
        return RefusalError(code, message, self.location)

    def run(self) -> Result:
        if self.class_node is not None:
            self._check_method()
        self.group = self._grouped_parameters()
        self._check_new_names()
        self.reads = self._reads_of_the_grouped_parameters()
        self.calls = self._calls()
        self._check_function_has_no_role()
        self._check_dynamic_access()
        self.dataclass_import_needed = not self._dataclass_is_already_imported()
        edits = self._edits()
        self._verify(edits)
        warnings = warnings_about(
            self.context, self.symbol, "would pass the arguments that are now grouped"
        )
        return Success(self.workspace.root_text, edits, warnings)

    def _function_at(
        self, offset: int
    ) -> tuple[ast.FunctionDef | ast.AsyncFunctionDef, Symbol, ast.ClassDef | None]:
        """The function, its symbol, and the module-level class it is a method of, if it is one."""
        at_cursor = self.bindings.occurrences_at_cursor(self.file.path, offset)
        if not at_cursor:
            raise RefusalError(
                RefusalCodes.NO_SYMBOL, "There is no name at the cursor."
            )
        symbol = at_cursor[0].symbol
        definitions = self.bindings.binding_occurrences_of(symbol)
        if (
            len(definitions) == 1
            and definitions[0].role is OccurrenceRole.DEFINITION
            and isinstance(definitions[0].node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ):
            function = definitions[0].node
            if (
                symbol.is_module_global
                and symbol.module == self.file.module_key
                and function in self.file.tree.body
                and not global_may_be_rebound(self.context, symbol)
            ):
                return function, symbol, None
            class_node = self.context.parents.of(self.file, function)
            if (
                isinstance(class_node, ast.ClassDef)
                and class_node in self.file.tree.body
            ):
                return function, symbol, class_node
        raise RefusalError(
            ExtractObjectFromArgumentsCodes.NOT_A_MODULE_FUNCTION,
            "The cursor is not on a function defined exactly once by a def directly in this file's module, or in a "
            "class directly in it.",
        )

    def _check_initializer(self) -> None:
        """`__init__` runs only when the class is called, which is then all its calls: refuses `__new__`, which gets
        the same arguments, and code that may reach the class or its `__init__` without naming the class.
        """
        module = self.bindings.module_of_file(self.file.path)
        if "__new__" in module.existing_scope_of(self.class_node).bound_names:
            raise self.refuse(
                ExtractObjectFromArgumentsCodes.CALL_NOT_CONVERTIBLE,
                f"{self.class_node.name} defines __new__, which gets the same arguments.",
            )
        for occurrence in self.bindings.occurrences:
            file = self.context.file(occurrence.file)
            where = file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
            is_attribute = occurrence.symbol.kind is SymbolKind.ATTRIBUTE
            if (
                is_attribute
                and occurrence.symbol.name == "__init__"
                and not self._is_on_builtin_super(file, occurrence.attribute_node)
            ):
                raise RefusalError(
                    ExtractObjectFromArgumentsCodes.CALL_NOT_CONVERTIBLE,
                    "This use of .__init__ is not super().__init__, so it may call the initializer.",
                    where,
                )
            origin = self.bindings.origin_of(occurrence.symbol)
            is_builtin = origin.kind is SymbolKind.BUILTIN or (
                origin.kind is SymbolKind.EXTERNAL and origin.module == "builtins"
            )
            reaches_builtins = (
                origin == Symbol(SymbolKind.EXTERNAL, "builtins", (), "")
                or occurrence.source_name == "__builtins__"
            )
            if (is_builtin and origin.name == "type") or reaches_builtins:
                raise RefusalError(
                    ExtractObjectFromArgumentsCodes.DYNAMIC_ACCESS_POSSIBLE,
                    f"type, or the builtins module that holds it, may give {self.class_node.name}, which code could then "
                    "call without naming it.",
                    where,
                )

    def _is_on_builtin_super(self, file: SourceFile, attribute: ast.Attribute) -> bool:
        receiver = attribute.value
        if (
            not (isinstance(receiver, ast.Call) and isinstance(receiver.func, ast.Name))
            or receiver.args
            or receiver.keywords
        ):
            return False
        module = self.bindings.module_of_file(file.path)
        return any(
            o.symbol == Symbol(SymbolKind.BUILTIN, "", (), "super")
            for o in module.occurrences_of_node(receiver.func)
        )

    def _check_method(self) -> None:
        """A method is called only as `self.method(...)` in its closed class, so those are all its calls."""
        class_node = self.class_node
        why = why_class_definition_is_not_closed(
            self.context, self.file, class_node
        ) or why_a_class_may_have_unseen_subclasses(
            self.context, symbol_of_class(self.context, self.file, class_node)
        )
        if why is None:
            other_uses = uses_of_class_other_than_calls(
                self.context, symbol_of_class(self.context, self.file, class_node)
            )
            if next(other_uses, None) is not None:
                why = (
                    "is used other than by calling it (such as a base class or a value)"
                )
        if why is not None:
            raise self.refuse(
                ExtractObjectFromArgumentsCodes.CLASS_NOT_CLOSED,
                f"{class_node.name} {why}, so self in its methods might not be an instance of it alone.",
            )
        name = self.function.name
        if name == "__init__":
            self._check_initializer()
        elif name.startswith("__"):
            raise self.refuse(
                ExtractObjectFromArgumentsCodes.NOT_A_MODULE_FUNCTION,
                f"{name} is a dunder or private name, which Python may call or look up by its spelling.",
            )
        if self.bindings.occurrences_of(
            self.symbol
        ) != self.bindings.binding_occurrences_of(self.symbol):
            raise self.refuse(
                ExtractObjectFromArgumentsCodes.CALL_NOT_CONVERTIBLE,
                f"The body of {class_node.name} uses {name} by name.",
            )
        positional = [*self.function.args.posonlyargs, *self.function.args.args]
        if not positional or positional[0].arg in self.names:
            raise self.refuse(
                ExtractObjectFromArgumentsCodes.PARAMETERS_NOT_GROUPABLE,
                "The method's first parameter is self, which cannot be grouped.",
            )

    def _grouped_parameters(self) -> list[ast.arg]:
        def not_groupable(why: str) -> RefusalError:
            return self.refuse(
                ExtractObjectFromArgumentsCodes.PARAMETERS_NOT_GROUPABLE, why
            )

        function = self.function
        if function.decorator_list or getattr(function, "type_params", None):
            raise not_groupable("The function has a decorator or type parameters.")
        if not statement_fills_its_lines(self.file, function):
            raise not_groupable("The function shares its lines.")
        parameters = function.args.args
        positions = sorted(
            i for i, parameter in enumerate(parameters) if parameter.arg in self.names
        )
        if (
            not self.names
            or len(set(self.names)) != len(self.names)
            or len(positions) != len(self.names)
        ):
            raise not_groupable(
                "Name each parameter once; only ordinary parameters (not *args, **kwargs, positional-only, or keyword-only) can be grouped."
            )
        if positions != list(range(positions[0], positions[-1] + 1)):
            raise not_groupable("The grouped parameters must be next to each other.")
        every_positional = [*function.args.posonlyargs, *parameters]
        first_with_default = len(every_positional) - len(function.args.defaults)
        if first_with_default < len(function.args.posonlyargs) + positions[0]:
            raise not_groupable(
                "A parameter before the group has a default, and the new parameter has none."
            )
        self.first_index = (
            len(function.args.posonlyargs) + positions[0] - self.receiver_count
        )
        """Where the new argument goes among the positional arguments that calls pass."""
        group = [parameters[i] for i in positions]
        for parameter in group:
            default = self._default_of(parameter)
            if default is not None and not isinstance(default, ast.Constant):
                raise not_groupable(
                    f"The default of {parameter.arg} is not a constant."
                )
            if parameter.arg.startswith("__"):
                raise not_groupable(
                    f"{parameter.arg} would be mangled in the new class."
                )
            if parameter.annotation is not None:
                if any(
                    isinstance(n, ast.Name) and n.id in self.names
                    for n in ast.walk(parameter.annotation)
                ):
                    raise not_groupable(
                        f"The annotation of {parameter.arg} would mean a field in the class body."
                    )
                if (
                    self.class_node is not None
                    and not self._annotation_means_the_same_outside_the_class(
                        parameter.annotation
                    )
                ):
                    raise not_groupable(
                        f"The annotation of {parameter.arg} uses a name of the class body, or a private name that is mangled there."
                    )
                if any(
                    _ANNOTATIONS_THAT_DATACLASS_TREATS_SPECIALLY.search(text)
                    for text in syntax_trees.spelled_in(parameter.annotation)
                ) or not can_annotate_a_field(
                    self.context, self.file, parameter.annotation
                ):
                    raise not_groupable(
                        f"The annotation of {parameter.arg} may behave differently on a field: accepted are classes, "
                        "and types made only of classes, of the workspace and the standard library."
                    )
            elif self._module_binds("object") or "object" in self.names:
                raise not_groupable(
                    "The module binds `object`, which annotates a field of a parameter without annotation."
                )
        return group

    def _annotation_means_the_same_outside_the_class(
        self, annotation: ast.expr
    ) -> bool:
        module = self.bindings.module_of_file(self.file.path)
        for node in ast.walk(annotation):
            spelled = getattr(node, "id", None) or getattr(node, "attr", None)
            if spelled is not None and spelled.startswith("__"):
                return False
            if isinstance(node, ast.Name) and node.id == self.class_node.name:
                return False
            if isinstance(node, ast.Name) and any(
                o.symbol.scope for o in module.occurrences_of_node(node)
            ):
                return False
        return True

    def _default_of(self, parameter: ast.arg) -> ast.expr | None:
        positional = [*self.function.args.posonlyargs, *self.function.args.args]
        index = positional.index(parameter) - (
            len(positional) - len(self.function.args.defaults)
        )
        if index < 0:
            return None
        return self.function.args.defaults[index]

    def _module_binds(self, name: str) -> bool:
        symbol = Symbol(SymbolKind.BINDING, self.file.module_key, (), name)
        return bool(self.bindings.binding_occurrences_of(symbol))

    def _check_new_names(self) -> None:
        def used(why: str) -> RefusalError:
            return self.refuse(ExtractObjectFromArgumentsCodes.NAME_ALREADY_USED, why)

        for name in (self.type_name, self.parameter_name):
            if (
                not name.isidentifier()
                or keyword.iskeyword(name)
                or name.startswith("__")
                or unicodedata.normalize("NFKC", name) != name
            ):
                raise used(f"{name!r} is not a usable identifier.")
        if self.type_name == self.parameter_name:
            raise used("The type and the parameter need different names.")
        if hasattr(builtins, self.type_name) or any(
            o.source_name == self.type_name
            for o in self.bindings.occurrences_in_file(self.file.path)
        ):
            raise used(f"{self.type_name} is already used.")
        role = role_of_global(self.context, self.file, self.type_name)
        if role is not None:
            raise used(f"{self.type_name} has a role in a module: {role.why}.")
        used_elsewhere = why_new_global_is_used_elsewhere(
            self.context, self.file, self.type_name
        )
        if used_elsewhere is not None:
            raise used(f"{used_elsewhere[0]}.")
        start, end = (
            self.file.start_offset(self.function),
            self.file.end_offset(self.function),
        )
        if any(
            o.source_name == self.parameter_name and start <= o.start_offset < end
            for o in self.bindings.occurrences_in_file(self.file.path)
        ):
            raise used(f"The function already uses {self.parameter_name}.")

    def _parameter_symbols(self) -> dict[Symbol, str]:
        module = self.bindings.module_of_file(self.file.path)
        return {
            module.occurrences_of_node(parameter)[0].symbol: parameter.arg
            for parameter in self.group
        }

    def _reads_of_the_grouped_parameters(self) -> list[Occurrence]:
        symbols = self._parameter_symbols()
        inside_strings = {
            id(inner)
            for node in ast.walk(self.function)
            if isinstance(node, _OPAQUE_STRING_NODES)
            for inner in ast.walk(node)
        }
        reads = []
        for occurrence in self.bindings.occurrences_in_file(self.file.path):
            is_grouped = occurrence.symbol in symbols or any(
                a in symbols for a in occurrence.alternatives
            )
            if not is_grouped or occurrence.role in (
                OccurrenceRole.PARAMETER,
                OccurrenceRole.KEYWORD_ARGUMENT,
            ):
                continue
            if (
                occurrence.role is not OccurrenceRole.READ
                or occurrence.alternatives
                or id(occurrence.node) in inside_strings
            ):
                raise self.refuse(
                    ExtractObjectFromArgumentsCodes.BODY_REBINDS_PARAMETER,
                    f"The body assigns, deletes, or declares {occurrence.source_name}, looks it up in a class body, or reads it in an f-string.",
                )
            reads.append(occurrence)
        return reads

    def _calls(self) -> list[_Call]:
        def not_convertible(why: str) -> RefusalError:
            return self.refuse(
                ExtractObjectFromArgumentsCodes.CALL_NOT_CONVERTIBLE, why
            )

        start, end = (
            self.file.start_offset(self.function),
            self.file.end_offset(self.function),
        )
        positional = self._positional_parameters_that_calls_pass()
        self.imports_to_extend: list[_ImportToExtend] = []
        if self.class_node is None or self.function.name == "__init__":
            call_sites = self._calls_by_name()
        else:
            call_sites = self._calls_on_self()
        calls = []
        for file, occurrence, node, module_qualifier in call_sites:
            if file is self.file and start <= occurrence.start_offset < end:
                raise not_convertible("The function calls itself.")
            if any(isinstance(a, ast.Starred) for a in node.args) or any(
                k.arg is None for k in node.keywords
            ):
                raise not_convertible("A call unpacks arguments.")
            if not self._binds_to_the_parameters(node):
                raise not_convertible(
                    "A call does not match the parameters, so it raises."
                )
            names: Container[str | None] = self.names
            written = sorted([*node.args, *node.keywords], key=file.start_offset)
            grouped_at = [
                index
                for index, argument in enumerate(written)
                if (
                    argument.arg
                    if isinstance(argument, ast.keyword)
                    else _name_at(positional, node.args.index(argument))
                )
                in names
            ]
            if not grouped_at:
                raise not_convertible("A call passes none of the grouped parameters.")
            if grouped_at != list(range(grouped_at[0], grouped_at[-1] + 1)):
                raise not_convertible(
                    "A call writes other arguments between the grouped ones, which would reorder them."
                )
            grouped = [written[i] for i in grouped_at]
            passes_a_keyword = any(
                isinstance(argument, ast.keyword) for argument in grouped
            )
            calls.append(
                _Call(
                    file,
                    node,
                    grouped[0],
                    grouped[-1],
                    passes_a_keyword,
                    module_qualifier,
                )
            )
        for first in calls:
            for second in calls:
                if first is not second and any(
                    inner is second.node for inner in ast.walk(first.node)
                ):
                    raise not_convertible("One call of the function is inside another.")
        return calls

    def _positional_parameters_that_calls_pass(self) -> list[str]:
        positional = [
            p.arg for p in [*self.function.args.posonlyargs, *self.function.args.args]
        ]
        return positional[self.receiver_count :]

    def _calls_by_name(
        self,
    ) -> Iterator[tuple[SourceFile, Occurrence, ast.Call, str | None]]:
        """Each call of the function (or, for `__init__`, of its class) by a name it is bound to, or as `m.name(...)`;
        plans the imports to extend.
        """
        check_no_import_only_may_mean(self.context, self.called_symbol)
        for occurrence in self.bindings.occurrences:
            if not self.bindings.may_use(occurrence, self.called_symbol):
                continue
            if occurrence.node is self.function or occurrence.node is self.class_node:
                continue
            file = self.context.file(occurrence.file)
            if isinstance(occurrence.node, ast.alias) and not occurrence.alternatives:
                if occurrence.role is OccurrenceRole.IMPORT_SOURCE_NAME:
                    self._extend_import(file, occurrence)
                    continue
                if occurrence.role is OccurrenceRole.IMPORT_BINDING:
                    continue
            parent = self.context.parents.of(file, occurrence.node)
            call = (
                parent
                if isinstance(parent, ast.Call) and parent.func is occurrence.node
                else None
            )
            if (
                call is None
                and self.class_node is None
                and not occurrence.alternatives
                and only_describes_the_function(self.context, file, occurrence.node)
            ):
                continue
            if (
                call is not None
                and occurrence.symbol.kind is SymbolKind.UNRESOLVED_NAME
            ):
                raise self.refuse(
                    ExtractObjectFromArgumentsCodes.CALL_NOT_CONVERTIBLE,
                    f"{file.path} calls the function by a name that a star import gives it, which may not give it "
                    "the new type.",
                )
            if call is None or occurrence.alternatives:
                raise self.refuse(
                    ExtractObjectFromArgumentsCodes.CALL_NOT_CONVERTIBLE,
                    f"{file.path} uses the function other than by calling it.",
                )
            module_qualifier = None
            if isinstance(occurrence.node, ast.Attribute):
                module_qualifier = self._module_qualifier(file, occurrence.node.value)
            yield file, occurrence, call, module_qualifier

    def _calls_on_self(self) -> Iterator[tuple[SourceFile, Occurrence, ast.Call, None]]:
        """Each `self.method(...)` in a method of the class; every other use of an attribute with the method's name
        is refused, since its object might be an instance of the class.
        """
        name = self.function.name
        for occurrence in self.bindings.occurrences:
            if (
                occurrence.symbol.kind is not SymbolKind.ATTRIBUTE
                or occurrence.symbol.name != name
            ):
                continue
            file = self.context.file(occurrence.file)
            parent = self.context.parents.of(file, occurrence.node)
            call = (
                parent
                if isinstance(parent, ast.Call) and parent.func is occurrence.node
                else None
            )
            receiver = (
                occurrence.node.value
                if isinstance(occurrence.node, ast.Attribute)
                else None
            )
            if (
                call is None
                or occurrence.role is not OccurrenceRole.ATTRIBUTE_READ
                or not isinstance(receiver, ast.Name)
                or class_whose_self_is(self.context, file, receiver)
                is not self.class_node
            ):
                where = file.location_of_offsets(
                    occurrence.start_offset, occurrence.end_offset
                )
                raise RefusalError(
                    ExtractObjectFromArgumentsCodes.CALL_NOT_CONVERTIBLE,
                    f"This use of .{name} is not a call self.{name}(...) in a method of {self.class_node.name}.",
                    where,
                )
            yield file, occurrence, call, None

    def _extend_import(self, file: SourceFile, occurrence: Occurrence) -> None:
        """Plans adding the new type to a `from ... import function`: the statement binds both at once, so wherever
        the function is bound by it, the type is too.
        """
        statement = self.context.parents.of(file, occurrence.node)
        module = self.bindings.module_of_file(file.path)
        bound = [
            o
            for o in module.occurrences_of_node(occurrence.node)
            if o.role is OccurrenceRole.IMPORT_BINDING
        ]
        if not isinstance(statement, ast.ImportFrom) or len(bound) != 1:
            raise self.refuse(
                ExtractObjectFromArgumentsCodes.CALL_NOT_CONVERTIBLE,
                f"{file.path} imports the function in a way that is not supported.",
            )
        if any(
            o.source_name == self.type_name
            for o in self.bindings.occurrences_in_file(file.path)
        ):
            raise self.refuse(
                ExtractObjectFromArgumentsCodes.NAME_ALREADY_USED,
                f"{file.path} already uses {self.type_name}.",
            )
        if any(extended.statement is statement for extended in self.imports_to_extend):
            raise self.refuse(
                ExtractObjectFromArgumentsCodes.CALL_NOT_CONVERTIBLE,
                f"{file.path} imports the function twice in one statement.",
            )
        self.imports_to_extend.append(
            _ImportToExtend(
                file,
                statement,
                bound[0].source_name,
                bound[0].symbol.with_name(self.type_name),
            )
        )

    def _module_qualifier(self, file: SourceFile, expression: ast.expr) -> str:
        """The text of `m` in a call `m.function(...)`, when `m` is a name bound only by an import of the module."""
        module = self.bindings.module_of_file(file.path)
        if isinstance(expression, ast.Name):
            for occurrence in module.occurrences_of_node(expression):
                chain = self.bindings.alias_chain(occurrence.symbol)
                bindings = self.bindings.binding_occurrences_of(occurrence.symbol)
                if (
                    not occurrence.alternatives
                    and chain[-1]
                    == Symbol(SymbolKind.MODULE, self.file.module_key, (), "")
                    and len(bindings) == 1
                    and bindings[0].role is OccurrenceRole.IMPORT_BINDING
                ):
                    return expression.id
        raise self.refuse(
            ExtractObjectFromArgumentsCodes.CALL_NOT_CONVERTIBLE,
            f"{file.path} calls the function through an expression other than a name bound only by an import of its module.",
        )

    def _binds_to_the_parameters(self, call: ast.Call) -> bool:
        arguments = self.function.args
        positional = [*arguments.posonlyargs, *arguments.args]
        kinds: list[tuple[ast.arg, inspect._ParameterKind, ast.expr | None]] = [
            (parameter, inspect.Parameter.POSITIONAL_ONLY, self._default_of(parameter))
            for parameter in arguments.posonlyargs
        ]
        kinds += [
            (
                parameter,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                self._default_of(parameter),
            )
            for parameter in positional[len(kinds) :]
        ]
        if arguments.vararg is not None:
            kinds.append((arguments.vararg, inspect.Parameter.VAR_POSITIONAL, None))
        kinds += [
            (parameter, inspect.Parameter.KEYWORD_ONLY, default)
            for parameter, default in zip(arguments.kwonlyargs, arguments.kw_defaults)
        ]
        if arguments.kwarg is not None:
            kinds.append((arguments.kwarg, inspect.Parameter.VAR_KEYWORD, None))
        kinds = kinds[self.receiver_count :]
        signature = inspect.Signature(
            [
                inspect.Parameter(
                    parameter.arg,
                    kind,
                    default=inspect.Parameter.empty if default is None else default,
                )
                for parameter, kind, default in kinds
            ]
        )
        try:
            signature.bind(*call.args, **{k.arg: k.value for k in call.keywords})
        except TypeError:
            return False
        return True

    def _check_function_has_no_role(self) -> None:
        """Being a constructor is not a role, but the class's name can have one, for what calls it by that name."""
        check_function_has_no_role(self.context, self.called_symbol, self.location)
        if self.class_node is not None and self.called_symbol is self.symbol:
            check_has_no_role(
                role_of_method(
                    self.context, self.file, self.class_node, self.function.name
                ),
                self.function.name,
                self.location,
            )

    def _check_dynamic_access(self) -> None:
        names_each_file_gains = [(self.file, self.called_symbol.name)] + [
            (extended.file, extended.function_name)
            for extended in self.imports_to_extend
        ]
        for file, function_name in names_each_file_gains:
            if f"{file.module_name}.{self.type_name}" in self.workspace.modules:
                raise self.refuse(
                    ExtractObjectFromArgumentsCodes.NAME_ALREADY_USED,
                    f"{self.type_name} is a submodule of {file.module_name}.",
                )
            for name in (function_name, self.type_name):
                for other, statement in imports_that_may_reach_by_another_module_name(
                    self.workspace, file, name
                ):
                    raise RefusalError(
                        RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
                        f"This import may reach {name} of {file.path} by a shorter module name, as when a directory "
                        "above it is an import root, which Extract Object from Arguments cannot follow.",
                        other.location_of_node(statement),
                    )
        new_symbol = Symbol(
            SymbolKind.BINDING, self.file.module_key, (), self.type_name
        )
        new_symbols_elsewhere = [
            extended.new_symbol for extended in self.imports_to_extend
        ]
        new_symbols = [new_symbol, *new_symbols_elsewhere]
        if is_spelled_nowhere(self.workspace, self.type_name):
            for file in (self.file, *(e.file for e in self.imports_to_extend)):
                why = why_unspelled_global_may_be_set(
                    self.context, file, self.type_name
                )
                if why is not None:
                    raise self.refuse(
                        ExtractObjectFromArgumentsCodes.NAME_ALREADY_USED,
                        f"{self.type_name} cannot be a new name of {file.path}: {why[0]}.",
                    )
            new_symbols = []
        for symbol in (
            self.symbol,
            self.called_symbol,
            *new_symbols,
            *self._parameter_symbols(),
        ):
            for _, description, where in find_access_by_spelling(
                self.context, [symbol], follows_star_imports=True
            ):
                raise RefusalError(
                    ExtractObjectFromArgumentsCodes.DYNAMIC_ACCESS_POSSIBLE,
                    f"{description} may use {symbol.name} by its spelling.",
                    where,
                )
        if self.class_node is not None:
            for _, description, where in find_dynamic_attribute_access(
                self.context, {self.function.name}
            ):
                raise RefusalError(
                    ExtractObjectFromArgumentsCodes.DYNAMIC_ACCESS_POSSIBLE,
                    f"{description} may use the method {self.function.name} by its spelling.",
                    where,
                )
        names_spelled_elsewhere = [self.type_name]
        if self.called_symbol is not self.symbol or self.class_node is None:
            names_spelled_elsewhere.append(self.called_symbol.name)
        for name in names_spelled_elsewhere:
            for (
                description,
                where,
            ) in find_uses_of_the_spelling_outside_the_binding_model(
                self.context, name
            ):
                raise RefusalError(
                    ExtractObjectFromArgumentsCodes.DYNAMIC_ACCESS_POSSIBLE,
                    f"{description} may mean {name}.",
                    where,
                )

    def _dataclass_is_already_imported(self) -> bool:
        """Whether `dataclass` above the function is dataclasses.dataclass; refuses when it is something else."""
        symbol = Symbol(SymbolKind.BINDING, self.file.module_key, (), "dataclass")
        definitions = self.bindings.binding_occurrences_of(symbol)
        shadowed = any(
            parts_of(path)[-1:] == ("dataclasses",) for path in self.workspace.files
        )
        if not shadowed:
            if not any(
                o.source_name == "dataclass"
                for o in self.bindings.occurrences_in_file(self.file.path)
            ):
                self._check_python_has_dataclasses()
                return False
            for statement in self.file.tree.body[
                : self.file.tree.body.index(self.statement_to_precede)
            ]:
                if (
                    len(definitions) == 1
                    and isinstance(statement, ast.ImportFrom)
                    and statement.module == "dataclasses"
                    and statement.level == 0
                    and definitions[0].node in statement.names
                ):
                    return True
        raise self.refuse(
            ExtractObjectFromArgumentsCodes.NAME_ALREADY_USED,
            "`dataclass` or `dataclasses` means something else here.",
        )

    def _check_python_has_dataclasses(self) -> None:
        if not PYTHON_HAS_DATACLASSES:
            raise self.refuse(
                ExtractObjectFromArgumentsCodes.PARAMETERS_NOT_GROUPABLE,
                "The new type is a dataclass, which this Python does not have: dataclasses are new in Python 3.7.",
            )

    def _class_text(self) -> str:
        lines = ["@dataclass(frozen=True)", f"class {self.type_name}:"]
        for parameter in self.group:
            annotation = "object"
            if parameter.annotation is not None:
                annotation = self._source_of(parameter.annotation)
            default = self._default_of(parameter)
            suffix = "" if default is None else f" = {self._source_of(default)}"
            lines.append(f"    {parameter.arg}: {annotation}{suffix}")
        return self.newline.join(lines) + self.newline * 3

    def _source_of(self, node: ast.AST) -> str:
        return self.file.text[self.file.start_offset(node) : self.file.end_offset(node)]

    def _annotated_parameter(self) -> str:
        return f"{self.parameter_name}: {self.type_name}"

    def _edits(self) -> tuple[TextEdit, ...]:
        file = self.file
        edit = self.workspace.edit
        first_line = file.position_of_offset(
            file.start_offset(self.statement_to_precede)
        ).line
        while first_line > 1 and file.text[
            file.line_start_offset(first_line - 1) :
        ].startswith("#"):
            first_line -= 1
        class_offset = file.line_start_offset(first_line)
        class_text = self._class_text()
        edits = []
        if self.dataclass_import_needed:
            line = "from dataclasses import dataclass" + self.newline
            earlier = file.tree.body[: file.tree.body.index(self.statement_to_precede)]
            imports = [
                s for s in earlier if isinstance(s, (ast.Import, ast.ImportFrom))
            ]
            if imports:
                after = file.position_of_offset(file.end_offset(imports[-1])).line + 1
                offset = file.line_start_offset(after)
                if offset == class_offset:
                    class_text = line + self.newline * 2 + class_text
                else:
                    edits.append(edit(file.path, offset, offset, line))
            else:
                class_text = line + self.newline * 2 + class_text
        edits.append(edit(file.path, class_offset, class_offset, class_text))
        start = file.start_offset(self.group[0])
        last_default = self._default_of(self.group[-1])
        end = file.end_offset(self.group[-1] if last_default is None else last_default)
        edits.append(edit(file.path, start, end, self._annotated_parameter()))
        for read in self.reads:
            edits.append(
                edit(
                    file.path,
                    read.start_offset,
                    read.end_offset,
                    f"{self.parameter_name}.{read.source_name}",
                )
            )
        for call in self.calls:
            first = call.file.start_offset(call.first_grouped)
            last = call.file.end_offset(call.last_grouped)
            prefix = f"{self.parameter_name}=" if call.passes_a_keyword else ""
            edits.append(
                edit(
                    call.file.path,
                    first,
                    last,
                    f"{prefix}{self._type_reference(call)}({call.file.text[first:last]})",
                )
            )
        for extended in self.imports_to_extend:
            end_of_names = extended.file.end_offset(extended.statement.names[-1])
            edits.append(
                edit(
                    extended.file.path,
                    end_of_names,
                    end_of_names,
                    f", {self.type_name}",
                )
            )
        return tuple(edits)

    def _type_reference(self, call: _Call) -> str:
        if call.module_qualifier is None:
            return self.type_name
        return f"{call.module_qualifier}.{self.type_name}"

    def _verify(self, edits: tuple[TextEdit, ...]) -> None:
        """The new syntax tree is the old one with exactly the intended changes."""
        try:
            new_workspace = verify_edits(
                self.workspace, edits, edited_regions_are_rewritten=True
            )
        except RefusalError as error:
            raise self.refuse(
                ExtractObjectFromArgumentsCodes.CALL_NOT_CONVERTIBLE,
                f"The text cannot be rewritten, perhaps because of parentheses around an argument: {error.message}",
            ) from error
        edited_paths = {edit.file for edit in edits}
        for path in edited_paths:
            if syntax_trees.dump(
                self._expected_tree(self.workspace.file(path))
            ) != syntax_trees.dump(new_workspace.file(path).tree):
                raise self.refuse(
                    ExtractObjectFromArgumentsCodes.CALL_NOT_CONVERTIBLE,
                    f"The text of {path} cannot be rewritten, perhaps because of parentheses around an argument.",
                )
        new_bindings = analyze_workspace(new_workspace)
        new_type = Symbol(SymbolKind.BINDING, self.file.module_key, (), self.type_name)
        for path in edited_paths:
            for occurrence in new_bindings.occurrences_in_file(path):
                if (
                    occurrence.source_name == self.type_name
                    and new_bindings.origin_of(occurrence.symbol) != new_type
                ):
                    raise self.refuse(
                        RefusalCodes.INTERNAL_VERIFICATION_FAILED,
                        f"{self.type_name} in {path} does not mean the new type.",
                    )

    def _expected_tree(self, file: SourceFile) -> ast.Module:
        """The file's tree with the calls, imports, and (in the function's own file) the function rewritten."""

        def position(node: ast.expr | ast.stmt | ast.keyword) -> tuple[int, int]:
            return node.lineno, node.col_offset

        read_positions = set()
        if file is self.file:
            read_positions = {position(read.expression_node) for read in self.reads}
        calls = {
            (position(call.node), call.node.end_col_offset): call
            for call in self.calls
            if call.file is file
        }
        grouping = self

        class Rewrite(ast.NodeTransformer):
            def visit_Name(self, node: ast.Name) -> ast.expr:
                if position(node) in read_positions:
                    return ast.Attribute(
                        ast.Name(grouping.parameter_name, ast.Load()),
                        node.id,
                        ast.Load(),
                    )
                return node

            def visit_Call(self, node: ast.Call) -> ast.expr:
                call = calls.get((position(node), node.end_col_offset))
                self.generic_visit(node)
                if call is None:
                    return node
                wanted = set(grouping.names)
                positional = grouping._positional_parameters_that_calls_pass()
                first = grouping.first_index
                inner_args = [
                    a
                    for i, a in enumerate(node.args)
                    if _name_at(positional, i) in wanted
                ]
                inner_keywords = [k for k in node.keywords if k.arg in wanted]
                type_reference = ast.Name(grouping.type_name, ast.Load())
                if call.module_qualifier is not None:
                    type_reference = ast.Attribute(
                        node.func.value, grouping.type_name, ast.Load()
                    )
                built = ast.Call(type_reference, inner_args, inner_keywords)
                outer_args = [
                    a
                    for i, a in enumerate(node.args)
                    if _name_at(positional, i) not in wanted
                ]
                outer_keywords = [k for k in node.keywords if k.arg not in wanted]
                if call.passes_a_keyword:
                    written_before = sum(
                        (k.lineno, k.col_offset) < position(call.first_grouped)
                        for k in outer_keywords
                    )
                    outer_keywords.insert(
                        written_before, ast.keyword(grouping.parameter_name, built)
                    )
                else:
                    outer_args.insert(first, built)
                return ast.Call(node.func, outer_args, outer_keywords)

        expected = copy.deepcopy(file.tree)
        extended = {
            (position(extended.statement), extended.statement.end_col_offset)
            for extended in self.imports_to_extend
            if extended.file is file
        }
        for node in ast.walk(expected):
            if (
                isinstance(node, ast.ImportFrom)
                and (position(node), node.end_col_offset) in extended
            ):
                node.names.append(ast.alias(self.type_name, None))
        if file is not self.file:
            return Rewrite().visit(expected)
        index = self.file.tree.body.index(self.statement_to_precede)
        function = expected.body[index]
        if self.class_node is not None:
            function = function.body[self.class_node.body.index(self.function)]
        expected = Rewrite().visit(expected)
        parameters = function.args.args
        start = self.function.args.args.index(self.group[0])
        parameters[start : start + len(self.group)] = [
            ast.arg(self.parameter_name, ast.Name(self.type_name, ast.Load()))
        ]
        defaults = function.args.defaults
        positional_count = len(self.function.args.posonlyargs) + len(
            self.function.args.args
        )
        first_with_default = positional_count - len(self.function.args.defaults)
        first_grouped = self.first_index + self.receiver_count
        grouped_defaults = range(first_grouped, first_grouped + len(self.group))
        function.args.defaults = [
            default
            for i, default in enumerate(defaults)
            if first_with_default + i not in grouped_defaults
        ]
        new_class = syntax_trees.parse(self._class_text().replace("\r\n", "\n")).body
        expected.body[index:index] = new_class
        if self.dataclass_import_needed:
            imports = [
                i
                for i, s in enumerate(expected.body[:index])
                if isinstance(s, (ast.Import, ast.ImportFrom))
            ]
            at = imports[-1] + 1 if imports else index
            expected.body[at:at] = syntax_trees.parse(
                "from dataclasses import dataclass"
            ).body
        return expected


def _name_at(positional_names: list[str], index: int) -> str | None:
    if index < len(positional_names):
        return positional_names[index]
    return None


def _add_parameter_object_options(command: argparse.ArgumentParser) -> None:
    parameters = command.add_mutually_exclusive_group(required=True)
    parameters.add_argument(
        f"--{PARAMETERS_OPTION}",
        nargs="+",
        type=lambda text: text.split(","),
        metavar="NAME,NAME...",
        help="the parameters to group",
    )
    # An older form, one name at a time.
    parameters.add_argument(
        "--parameter",
        action="append",
        type=lambda text: [text],
        dest=PARAMETERS_OPTION,
        help=argparse.SUPPRESS,
    )
    command.add_argument("--type-name", required=True)
    command.add_argument("--parameter-name")


DESCRIPTOR = RefactoringDescriptor(
    name="extract-object-from-arguments",
    help="group parameters of a function into a new frozen dataclass",
    location_kind=AtCursor(),
    request_class=ExtractObjectFromArgumentsRequest,
    run=extract_object_from_arguments,
    request_from_options=lambda location, options: ExtractObjectFromArgumentsRequest(
        location.file,
        location.start,
        *parameter_object_options_from(options),
        location.selection_pattern,
    ),
    add_command_line_options=_add_parameter_object_options,
    request_from_command_line=lambda location, arguments: (
        ExtractObjectFromArgumentsRequest(
            location.file,
            location.start,
            tuple(name for names in arguments.parameters for name in names),
            arguments.type_name,
            arguments.parameter_name,
            location.selection_pattern,
        )
    ),
)
