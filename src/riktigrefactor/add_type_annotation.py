"""Add Type Annotation: writes down the type of a parameter, a returned value, a variable, or an attribute.

See docs/add-type-annotation.md. The caller gives the type. This module proves that adding it does not change what the
program does, and makes no claim that the type is right.
"""

from __future__ import annotations

import argparse
import ast
import copy
import importlib
import re
import sys
import warnings
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Union

from riktigrefactor import syntax_trees
from riktigrefactor.annotation_readers import AnnotationReaders, FunctionNode
from riktigrefactor.class_namespaces import origin_of_expression, standard_object
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.field_annotations import can_annotate_a_field
from riktigrefactor.independent_expressions import IndependentExpressions
from riktigrefactor.names_set_from_outside import (
    why_name_may_not_be_the_builtin,
)
from riktigrefactor.own_scope import FUNCTIONS, nodes_of_the_scope
from riktigrefactor.protocol import (
    ALL_DYNAMIC_ACCESSES_OPTION,
    TYPE_OPTION,
    TYPES_OPTION,
    AddTypeAnnotationRequest,
    Location,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    experimental_refactoring,
    true_or_false_option,
)
from riktigrefactor.refactoring_descriptor import (
    AtCursor,
    RefactoringDescriptor,
    UsageError,
)
from riktigrefactor.reorder_parameters import _parameters_with_defaults
from riktigrefactor.reordered_lists import significant_characters
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class AddTypeAnnotationCodes:
    """The refusal codes of Add Type Annotation (see refusal-codes.md)."""

    NOT_ANNOTATABLE = "not-annotatable"
    ALREADY_ANNOTATED = "already-annotated"
    TYPE_NOT_CERTAIN = "type-not-certain"
    TYPE_NOT_SUPPORTED = "type-not-supported"
    ANNOTATION_MAY_FAIL = "annotation-may-fail"
    ANNOTATIONS_MAY_BE_READ = "annotations-may-be-read"


_Codes = AddTypeAnnotationCodes
_RETURN = "return"
_Annotated = Union[ast.arg, ast.FunctionDef, ast.AsyncFunctionDef, ast.Assign]
_PARTS_OF_A_TYPE = (
    ast.Name, ast.Attribute, ast.Subscript, ast.BinOp, ast.BitOr, ast.Tuple, ast.List, ast.Constant, ast.UnaryOp,
    ast.USub, ast.Starred, ast.expr_context,
)  # fmt: skip
_ANNOTATIONS_ARE_EVALUATED_LATER = sys.version_info >= (3, 14)
_QUOTE_IT = (
    'Quote the type, as in "Order", or add `from __future__ import annotations` to the file first; then it is not '
    "evaluated."
)
_THE_TYPE_IS_NOT_CHECKED = (
    "Whether the type is right is not checked here; a type checker does that."
)


@dataclass(frozen=True)
class _Annotation:
    """One type to add, at a node of the old tree."""

    node: _Annotated
    text: str
    type: ast.expr


@experimental_refactoring
def add_type_annotation(
    request: AddTypeAnnotationRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    refactoring = _AddTypeAnnotation(context, request)
    edits = refactoring.edits()
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    refactoring.check_result(new_workspace)
    return Success(workspace.root_text, tuple(edits))


class _AddTypeAnnotation:
    def __init__(
        self, context: AnalyzedWorkspace, request: AddTypeAnnotationRequest
    ) -> None:
        self.context = context
        self.file = context.file(request.file)
        self.module = context.bindings.module_of_file(self.file.path)
        self.target = self._target_at(self.file.offset_of_position(request.position))
        self.allows_dynamic_access = request.allow_dynamic_access
        self.annotations = [
            self._annotation(node, text)
            for node, text in self._wanted_annotations(request)
        ]
        for annotation in self.annotations:
            self._check_can_be_annotated(annotation.node)

    def _location(self, node: ast.AST) -> Location:
        return self.file.location_of_node(node)

    # ---- what gets a type --------------------------------------------------------------------------------------

    def _target_at(self, offset: int) -> _Annotated:
        for occurrence in self.module.occurrences:
            if not occurrence.start_offset <= offset <= occurrence.end_offset:
                continue
            node = occurrence.node
            if occurrence.role is OccurrenceRole.PARAMETER and isinstance(
                node, ast.arg
            ):
                return node
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return node
            statement = self._assignment_to(node)
            if statement is not None:
                return statement
        raise RefusalError(
            _Codes.NOT_ANNOTATABLE,
            "The cursor is not on something that can get a type: the name of a function in its def, a parameter there, or "
            "the only target of an assignment, a name or an attribute.",
            self.file.location_of_offsets(offset, offset),
        )

    def _assignment_to(self, node: ast.AST) -> ast.Assign | None:
        parent = self.context.parents.of(self.file, node)
        while isinstance(parent, ast.Attribute):
            node, parent = parent, self.context.parents.of(self.file, parent)
        if isinstance(parent, ast.AnnAssign) and parent.target is node:
            raise self._already_annotated(parent)
        if isinstance(parent, ast.Assign) and parent.targets == [node]:
            return parent
        return None

    def _already_annotated(self, node: ast.AST) -> RefusalError:
        return RefusalError(
            _Codes.ALREADY_ANNOTATED,
            "It has an annotation already.",
            self._location(node),
        )

    def _wanted_annotations(
        self, request: AddTypeAnnotationRequest
    ) -> Iterator[tuple[_Annotated, str]]:
        target = self.target
        if request.types:
            if not isinstance(target, FUNCTIONS) or request.type is not None:
                raise RefusalError(
                    _Codes.NOT_ANNOTATABLE,
                    "Several types are for one function: put the cursor on its name, and give the type of the returned "
                    f"value as {_RETURN}.",
                    self._location(target),
                )
            parameters: dict[str, _Annotated] = {
                parameter.arg: parameter
                for parameter, _ in _parameters_with_defaults(target.args)
            }
            for name, text in request.types:
                found = target if name == _RETURN else parameters.get(name.lstrip("*"))
                if found is None:
                    raise RefusalError(
                        _Codes.NOT_ANNOTATABLE,
                        f"{target.name} has no parameter {name}.",
                        self._location(target),
                    )
                yield found, text
        elif request.type is not None:
            yield target, request.type
        else:
            self._check_returns_nothing()
            yield target, "None"

    def _check_returns_nothing(self) -> None:
        """Without a type, only `-> None` is added, where the code alone says so."""
        target = self.target
        why = None
        if not isinstance(target, FUNCTIONS):
            why = "only what a function returns can be certain from the code"
        else:
            own = list(nodes_of_the_scope(target.body))
            returns = [node for node in own if isinstance(node, ast.Return)]
            if any(isinstance(node, (ast.Yield, ast.YieldFrom)) for node in own):
                why = "the function is a generator"
            elif not all(
                node.value is None
                or (isinstance(node.value, ast.Constant) and node.value.value is None)
                for node in returns
            ):
                why = "the function returns a value"
            elif all(_does_nothing(statement) for statement in target.body) or (
                not returns and _may_never_end(target.body[-1])
            ):
                why = "the function may be a placeholder, or never return"
        if why is not None:
            raise RefusalError(
                _Codes.TYPE_NOT_CERTAIN,
                f"No type is given, and {why}.",
                self._location(target),
                f"Give the type. {_THE_TYPE_IS_NOT_CHECKED}",
            )

    def _annotation(self, node: _Annotated, text: str) -> _Annotation:
        text = text.strip()
        return _Annotation(node, text, self._parsed_type(node, text))

    def _parsed_type(self, target: ast.AST, text: str) -> ast.expr:
        parsed = _parsed(text)
        if parsed is None or not all(
            _can_be_in_a_type(node) for node in _parts(parsed)
        ):
            raise RefusalError(
                _Codes.TYPE_NOT_SUPPORTED,
                f"{text!r} is not a type of names, attributes, subscripts, `|`, literals, and quoted types, in one line.",
                self._location(target),
            )
        return parsed

    # ---- whether it can have one -------------------------------------------------------------------------------

    def _check_can_be_annotated(self, node: _Annotated) -> None:
        if isinstance(node, ast.arg):
            function = self.context.parents.of(self.file, node)
            while isinstance(function, ast.arguments):
                function = self.context.parents.of(self.file, function)
            if not isinstance(function, FUNCTIONS):
                raise RefusalError(
                    _Codes.NOT_ANNOTATABLE,
                    "A parameter of a lambda has no place for a type.",
                    self._location(node),
                )
            if node.annotation is not None:
                raise self._already_annotated(node)
            self._check_nothing_reads_function(function)
        elif isinstance(node, ast.Assign):
            self._check_assignment(node)
        else:
            if node.returns is not None:
                raise self._already_annotated(node)
            self._check_nothing_reads_function(node)

    def _check_nothing_reads_function(self, function: FunctionNode) -> None:
        [symbol] = [
            occurrence.symbol
            for occurrence in self.module.occurrences_of_node(function)
            if occurrence.role is OccurrenceRole.DEFINITION
        ]
        found = AnnotationReaders(self.context).why_function_may_be_read(
            self.file, function, symbol, self.allows_dynamic_access
        )
        if found is None:
            return
        raise RefusalError(
            _Codes.ANNOTATIONS_MAY_BE_READ,
            f"{found.what} may read the annotations of {function.name}, and do something else when it has them.",
            found.where,
            self._suggestion_to_allow() if found.needs_dynamic_access else None,
        )

    def _check_assignment(self, statement: ast.Assign) -> None:
        file, target = self.file, statement.targets[0]
        after = next(
            significant_characters(
                file.text, file.end_offset(target), file.start_offset(statement.value)
            )
        )
        why = None
        if (
            not isinstance(target, (ast.Name, ast.Attribute))
            or file.start_offset(statement) != file.start_offset(target)
            or file.text[after] != "="
        ):
            why = "Only a name or an attribute without parentheses can get a type in an assignment."
        elif sys.version_info < (3, 6):
            why = "Before Python 3.6, a variable or attribute cannot have a type."
        elif sys.version_info < (3, 8) and _needs_parentheses(file, statement.value):
            why = "Before Python 3.8, the value has to be in parentheses when the variable has a type."
        holder = self._scope_around(statement)
        if why is None and not isinstance(holder, FUNCTIONS):
            why = self._why_not_outside_a_function(holder, target)
        if why is None and isinstance(target, ast.Name):
            scope = self.module.scope_of(holder)
            [occurrence] = self.module.occurrences_of_node(target)
            if scope is None or occurrence.symbol.scope != scope.path:
                why = f"{target.id} is a variable of another scope there, and Python does not accept a type for it."
            elif any(
                isinstance(node, (ast.Global, ast.Nonlocal)) and target.id in node.names
                for node in ast.walk(holder)
            ):
                why = f"{target.id} is declared global or nonlocal, and Python does not accept a type for it."
        if why is not None:
            raise RefusalError(_Codes.NOT_ANNOTATABLE, why, self._location(target))

    def _why_not_outside_a_function(
        self, holder: ast.AST, target: ast.expr
    ) -> str | None:
        if isinstance(target, ast.Attribute):
            return "Outside a function, only a name can get a type here."
        if not isinstance(holder, ast.Module):
            return (
                "In the body of a class, a variable with a type can be a field, as for @dataclass; that is not supported "
                "yet."
            )
        found = AnnotationReaders(self.context).why_module_may_be_read(self.file)
        if found is None or self.allows_dynamic_access:
            return None
        raise RefusalError(
            _Codes.ANNOTATIONS_MAY_BE_READ,
            f"{found.what} may see that the module has annotations.",
            found.where,
            self._suggestion_to_allow(),
        )

    def _scope_around(self, node: ast.AST) -> ast.AST:
        parent = self.context.parents.of(self.file, node)
        while parent is not None and not isinstance(
            parent, (*FUNCTIONS, ast.ClassDef, ast.Module)
        ):
            parent = self.context.parents.of(self.file, parent)
        assert parent is not None
        return parent

    def _suggestion_to_allow(self) -> str:
        return (
            "To add the type anyway, which can change behavior, set the option "
            f"{ALL_DYNAMIC_ACCESSES_OPTION}."
        )

    # ---- the change --------------------------------------------------------------------------------------------

    def edits(self) -> list[TextEdit]:
        edits = [self._edit_of(annotation) for annotation in self.annotations]
        return sorted(edits, key=lambda edit: edit.start)

    def _edit_of(self, annotation: _Annotation) -> TextEdit:
        file, node = self.file, annotation.node
        if isinstance(node, FUNCTIONS):
            end = self._end_of_the_parameters(node)
            return self._edit(end, end, f" -> {annotation.text}")
        end = file.end_offset(node.targets[0] if isinstance(node, ast.Assign) else node)
        text = file.text
        has_a_default_value_beside_it = (
            isinstance(node, ast.arg)
            and text[end : end + 1] == "="
            and not text[end + 1 : end + 2].isspace()
        )
        if has_a_default_value_beside_it:
            return self._edit(end, end + 1, f": {annotation.text} = ")
        return self._edit(end, end, f": {annotation.text}")

    def _edit(self, start: int, end: int, text: str) -> TextEdit:
        return self.context.workspace.edit(self.file.path, start, end, text)

    def _end_of_the_parameters(self, function: FunctionNode) -> int:
        """After the parenthesis that closes them."""
        file = self.file
        inside = [
            node
            for node in [
                *ast.walk(function.args),
                *getattr(function, "type_params", ()),
            ]
            if hasattr(node, "lineno")
        ]
        [name] = [
            occurrence
            for occurrence in self.module.occurrences_of_node(function)
            if occurrence.role is OccurrenceRole.DEFINITION
        ]
        start = max([name.end_offset, *(file.end_offset(node) for node in inside)])
        characters = list(
            significant_characters(
                file.text, start, file.start_offset(function.body[0])
            )
        )
        return next(
            position + 1
            for position, following in zip(characters, characters[1:])
            if file.text[position] == ")" and file.text[following] == ":"
        )

    # ---- the result --------------------------------------------------------------------------------------------

    def check_result(self, new_workspace: Workspace) -> None:
        new_file = new_workspace.file(self.file.path)
        self._check_only_annotations_are_new(new_file)
        new_context = AnalyzedWorkspace(new_workspace, analyze_workspace(new_workspace))
        added = self._added_annotations(new_file)
        has_the_future_import = _has_the_future_import(self.file)
        for annotation, new in zip(self.annotations, added):
            check = _CheckOfNames(new_context, new_file, self, annotation)
            check.check_names(new)
            is_local = isinstance(annotation.node, ast.Assign) and isinstance(
                self._scope_around(annotation.node), FUNCTIONS
            )
            if not (
                _ANNOTATIONS_ARE_EVALUATED_LATER or has_the_future_import or is_local
            ):
                check.check_evaluation(new)

    def _added_annotations(self, new_file: SourceFile) -> list[ast.expr]:
        """The new nodes, found by their order, as the trees are equal but for the annotations."""
        old, new = _annotatable(self.file.tree), _annotatable(new_file.tree)
        place = {id(node): index for index, node in enumerate(old)}
        return [
            _annotation_of(new[place[id(annotation.node)]])
            for annotation in self.annotations
        ]

    def _check_only_annotations_are_new(self, new_file: SourceFile) -> None:
        old = self.file.tree
        expected = copy.deepcopy(old)
        counterpart = dict(zip(map(id, ast.walk(old)), ast.walk(expected)))
        for annotation in self.annotations:
            node = counterpart[id(annotation.node)]
            if isinstance(node, ast.arg):
                node.annotation = annotation.type
            elif isinstance(node, FUNCTIONS):
                node.returns = annotation.type
            elif isinstance(node, ast.Assign):
                [target] = node.targets
                assert isinstance(target, (ast.Name, ast.Attribute))
                is_name = int(isinstance(target, ast.Name))
                holder = self.context.parents.of(self.file, annotation.node)
                _replace(
                    counterpart[id(holder)],
                    node,
                    ast.AnnAssign(target, annotation.type, node.value, is_name),
                )
        if syntax_trees.dump(expected) != syntax_trees.dump(new_file.tree):
            raise RefusalError(
                RefusalCodes.INTERNAL_VERIFICATION_FAILED,
                f"{self.file.path} changed in a way other than adding the types.",
            )


class _CheckOfNames:
    """Whether the names in a type, as it is in the new file, are known, and certain to be bound when it is evaluated."""

    def __init__(
        self,
        context: AnalyzedWorkspace,
        file: SourceFile,
        refactoring: _AddTypeAnnotation,
        annotation: _Annotation,
    ) -> None:
        self.context = context
        self.file = file
        self.refactoring = refactoring
        self.annotation = annotation
        self.location = refactoring.file.location_of_node(annotation.node)

    def check_names(self, new: ast.expr) -> None:
        for node in _parts(new):
            if isinstance(node, ast.Name):
                symbol = self._occurrence_of(node).symbol
                if symbol.kind is SymbolKind.BUILTIN or symbol.is_module_global:
                    continue
                if symbol.kind is SymbolKind.BINDING:
                    raise self._not_supported(
                        f"{node.id} is not a name of the module there, but of a function or a class around it."
                    )
                raise self._not_supported(f"Nothing in the file binds {node.id}.")
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self._check_quoted(node.value)

    def _occurrence_of(self, node: ast.Name) -> Occurrence:
        found = self.context.bindings.module_of_file(
            self.file.path
        ).occurrences_of_node(node)
        if len(found) != 1:
            raise self._not_supported(f"What {node.id} means there is not certain.")
        return found[0]

    def _check_quoted(self, text: str) -> None:
        quoted = _parsed(text)
        if quoted is None or not all(
            _can_be_in_a_type(node) for node in _parts(quoted)
        ):
            raise self._not_supported(f"{text!r} is not a type.")
        names = self.context.bindings.module_of_file(self.file.path).module_level_names
        builtins = vars(importlib.import_module("builtins"))
        for node in _parts(quoted):
            if isinstance(node, ast.Name) and not (
                node.id in names or node.id in builtins
            ):
                raise self._not_supported(f"Nothing in the file binds {node.id}.")

    def _not_supported(self, message: str) -> RefusalError:
        return RefusalError(
            _Codes.TYPE_NOT_SUPPORTED,
            message,
            self.location,
            f"Give a type whose names the module has; import them first if they are missing. {_THE_TYPE_IS_NOT_CHECKED}",
        )

    def check_evaluation(self, new: ast.expr) -> None:
        if isinstance(new, ast.Constant):
            return
        expressions = IndependentExpressions(self.context)
        for node in _evaluated_parts(new):
            why = None
            if isinstance(node, ast.Name):
                occurrence = self._occurrence_of(node)
                if occurrence.alternatives:
                    why = f"{node.id} may be one of several things"
                elif occurrence.symbol.kind is SymbolKind.BUILTIN:
                    why = why_name_may_not_be_the_builtin(self.context, occurrence)
                elif not expressions.is_bound_once_for_good(occurrence.symbol):
                    why = f"{node.id} is not certainly bound by then, once and for good"
            elif isinstance(node, ast.Attribute):
                why = self._why_attribute_may_fail(node)
            if why is not None:
                raise self._may_fail(why)
        if not can_annotate_a_field(self.context, self.file, new):
            version = f"{sys.version_info[0]}.{sys.version_info[1]}"
            raise self._may_fail(
                f"{self.annotation.text} is not known to be a type that Python {version} can evaluate"
            )

    def _why_attribute_may_fail(self, node: ast.Attribute) -> str | None:
        origin = origin_of_expression(self.context, self.file, node)
        if origin is None or origin.kind is not SymbolKind.EXTERNAL:
            return f"{node.attr} is an attribute that is not certainly there by then"
        if standard_object(origin) is None:
            return f"{origin.module}.{origin.name} is not from the standard library"
        members = vars(importlib.import_module(origin.module))
        if origin.name.partition(".")[0] not in members:
            return f"{origin.module} computes {origin.name} when it is read"
        return None

    def _may_fail(self, why: str) -> RefusalError:
        return RefusalError(
            _Codes.ANNOTATION_MAY_FAIL,
            f"Python evaluates the type when it runs the statement, and {why}.",
            self.location,
            _QUOTE_IT,
        )


def _parsed(text: str) -> ast.expr | None:
    if not text.strip() or re.search(r"[\r\n#]", text):
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            parsed = syntax_trees.parse(text.strip(), mode="eval")
    except (SyntaxError, ValueError, SyntaxWarning, DeprecationWarning):
        return None
    return parsed.body


def _can_be_in_a_type(node: ast.AST) -> bool:
    return isinstance(node, _PARTS_OF_A_TYPE)


def _parts(node: ast.AST) -> Iterator[ast.AST]:
    """The nodes of a type, without the values of a `Literal` and what `Annotated` says besides the type."""
    yield node
    if isinstance(node, ast.Subscript):
        generic = getattr(node.value, "attr", getattr(node.value, "id", None))
        if generic == "Literal":
            yield from _parts(node.value)
            return
    for child in ast.iter_child_nodes(node):
        yield from _parts(child)


def _evaluated_parts(node: ast.AST) -> Iterator[ast.AST]:
    """The outermost dotted paths, and the name that each starts with."""
    if isinstance(node, ast.Attribute):
        yield node
        while isinstance(node, ast.Attribute):
            node = node.value
        yield node
    elif isinstance(node, ast.Name):
        yield node
    else:
        for child in ast.iter_child_nodes(node):
            yield from _evaluated_parts(child)


def _does_nothing(statement: ast.stmt) -> bool:
    return isinstance(statement, (ast.Pass, ast.Raise)) or (
        isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant)
    )


def _may_never_end(statement: ast.stmt) -> bool:
    return isinstance(statement, ast.Raise) or (
        isinstance(statement, ast.While) and isinstance(statement.test, ast.Constant)
    )


def _has_the_future_import(file: SourceFile) -> bool:
    return any(
        isinstance(statement, ast.ImportFrom)
        and statement.module == "__future__"
        and any(alias.name == "annotations" for alias in statement.names)
        for statement in file.tree.body
    )


def _replace(holder: ast.AST, old: ast.stmt, new: ast.stmt) -> None:
    for _, value in ast.iter_fields(holder):
        if isinstance(value, list):
            value[:] = [new if item is old else item for item in value]


def _needs_parentheses(file: SourceFile, value: ast.expr) -> bool:
    """`a, b` and `yield`, as they are written."""
    is_open = isinstance(value, ast.Tuple) and not file.text_of(value).startswith("(")
    return is_open or isinstance(value, (ast.Yield, ast.YieldFrom))


def _annotatable(tree: ast.AST) -> list[ast.AST]:
    """In the same order, whether or not they have a type."""
    found: list[ast.AST] = []

    def visit(node: ast.AST) -> None:
        if isinstance(node, (ast.arg, ast.Assign, ast.AnnAssign, *FUNCTIONS)):
            found.append(node)
        for child in ast.iter_child_nodes(node):
            visit(child)

    visit(tree)
    return found


def _annotation_of(node: ast.AST) -> ast.expr:
    found = node.returns if isinstance(node, FUNCTIONS) else None
    if isinstance(node, (ast.arg, ast.AnnAssign)):
        found = node.annotation
    assert found is not None
    return found


def _text_option(options: dict[str, object], name: str) -> str | None:
    value = options.get(name)
    if value is not None and not isinstance(value, str):
        raise ValueError(f'the option "{name}" is a string.')
    return value


def _types_option(options: dict[str, object]) -> tuple[tuple[str, str], ...]:
    value = options.get(TYPES_OPTION, {})
    if not isinstance(value, dict) or not all(
        isinstance(text, str) for text in value.values()
    ):
        raise ValueError(
            f'the option "{TYPES_OPTION}" is an object with a type for each name of a parameter, or "{_RETURN}".'
        )
    return tuple((str(name), str(text)) for name, text in value.items())


_NAMED_TYPE = re.compile(r"^(\*{0,2}\w+)\s*=(?!=)\s*(.*)$", re.DOTALL)


def _request_from_command_line(
    location: Location, arguments: argparse.Namespace
) -> AddTypeAnnotationRequest:
    unnamed = [text for text in arguments.type if _NAMED_TYPE.match(text) is None]
    named = [
        match.groups() for match in map(_NAMED_TYPE.match, arguments.type) if match
    ]
    if len(unnamed) > 1 or (unnamed and named):
        raise UsageError(
            "Give one --type TYPE, or a --type NAME=TYPE for each parameter, with return=TYPE for the returned value."
        )
    if len({name for name, _ in named}) != len(named):
        raise UsageError("Two --type options are for the same name.")
    return AddTypeAnnotationRequest(
        location.file,
        location.start,
        location.selection_pattern,
        type=unnamed[0] if unnamed else None,
        types=tuple((name, text) for name, text in named),
        allow_dynamic_access=arguments.allow_dynamic_access,
    )


def _add_command_line_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--type",
        action="append",
        default=[],
        metavar="TYPE",  # one with brackets makes `--help` fail on Python 3.5
        help="the type of what the cursor is on; or, on the name of a function, NAME=TYPE for each parameter, "
        "and return=TYPE; may be repeated. Without it, a function that returns nothing gets -> None",
    )
    command.add_argument(
        "--allow-dynamic-access",
        action="store_true",
        help="add the type even if code that reads annotations may reach the function by getattr, vars(), eval, or the "
        "like; this can change behavior",
    )


DESCRIPTOR = RefactoringDescriptor(
    name="add-type-annotation",
    help="add the type you give to a parameter, a returned value, a variable, or an attribute, where that changes nothing",
    location_kind=AtCursor(),
    request_class=AddTypeAnnotationRequest,
    run=add_type_annotation,
    request_from_options=lambda location, options: AddTypeAnnotationRequest(
        location.file,
        location.start,
        location.selection_pattern,
        type=_text_option(options, TYPE_OPTION),
        types=_types_option(options),
        allow_dynamic_access=true_or_false_option(options, ALL_DYNAMIC_ACCESSES_OPTION),
    ),
    add_command_line_options=_add_command_line_options,
    request_from_command_line=_request_from_command_line,
)
