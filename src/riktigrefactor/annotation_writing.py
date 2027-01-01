"""What the refactorings that write annotations share: Add Type Annotation and Change Type Annotation.

The caller gives the types. This module proves that having them does not change what the program does, within
docs/limitations.md, and makes no claim that they are right.
"""

from __future__ import annotations

import argparse
import ast
import re
import warnings
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, TypeVar, Union

from riktigrefactor import syntax_trees
from riktigrefactor.annotation_readers import AnnotationReaders, FunctionNode, Reader
from riktigrefactor.class_namespaces import (
    lookup_in_a_class_that_may_not_be_plain,
    origin_of_expression,
    standard_object,
)
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.field_annotations import can_annotate_a_field
from riktigrefactor.matching_nodes import MatchingNodes
from riktigrefactor.names_set_from_outside import (
    module_binds_type_before,
)
from riktigrefactor.own_scope import FUNCTIONS
from riktigrefactor.protocol import (
    ALLOW_ANNOTATION_READERS_OPTION,
    TYPE_IMPORTS_OPTION,
    TYPE_OPTION,
    TYPES_OPTION,
    AnnotationRequest,
    Location,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    true_or_false_option,
)
from riktigrefactor.python_version import name_of
from riktigrefactor.refactoring_descriptor import UsageError
from riktigrefactor.reorder_parameters import _parameters_with_defaults
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.strings_as_types import has_the_future_import
from riktigrefactor.type_imports import TypeImports, is_only_for_type_checkers
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class AnnotationCodes:
    """The refusal codes of the refactorings of annotations."""

    NOT_ANNOTATABLE = "not-annotatable"
    ALREADY_ANNOTATED = "already-annotated"
    TYPE_NOT_CERTAIN = "type-not-certain"
    TYPE_NOT_SUPPORTED = "type-not-supported"
    ANNOTATION_MAY_FAIL = "annotation-may-fail"
    ANNOTATIONS_MAY_BE_READ = "annotations-may-be-read"


ANNOTATION_READER_ASSUMED_WARNING = "annotation-reader-assumed"


RETURN = "return"
Annotated = Union[
    ast.arg, ast.FunctionDef, ast.AsyncFunctionDef, ast.Assign, ast.AnnAssign
]
_PARTS_OF_A_TYPE = (
    ast.Name, ast.Attribute, ast.Subscript, ast.BinOp, ast.BitOr, ast.Tuple, ast.List, ast.Constant, ast.UnaryOp,
    ast.USub, ast.Starred, ast.expr_context,
)  # fmt: skip
_QUOTE_IT = (
    'Quote the type, as in "Order", or add `from __future__ import annotations` to the file first; then it is not '
    "evaluated."
)
_GIVE_THE_IMPORT = (
    f"Give the import that binds it in {TYPE_IMPORTS_OPTION}, as in --type-import 'from shop import Order'; it is written "
    "where it never runs."
)
THE_TYPE_IS_NOT_CHECKED = (
    "Whether the type is right is not checked here; a type checker does that."
)


@dataclass(frozen=True)
class Annotation:
    """One type to write, at a node of the old tree."""

    node: Annotated
    text: str
    type: ast.expr


if TYPE_CHECKING:
    from typing import Protocol

    class KindOfWriting(Protocol):
        """What the refactorings do differently."""

        def assignment_to(self, node: ast.AST) -> ast.Assign | ast.AnnAssign | None:
            """The statement whose target the node is, when it can get the type."""

        def wanted_annotations(
            self, request: AnnotationRequest
        ) -> Iterator[tuple[Annotated, str]]:
            """What gets a type, and its text."""

        def check_can_be_annotated(self, node: Annotated) -> None: ...

        def edit_of(self, annotation: Annotation) -> TextEdit: ...

        def put_in(self, copies: MatchingNodes, annotation: Annotation) -> None:
            """Gives the copy of the node its type, for the comparison with the new tree."""


def write_annotations(
    kind: Callable[[WritingAnnotations], KindOfWriting],
    request: AnnotationRequest,
    workspace: Workspace,
) -> Result:
    check_selection_pattern(request, workspace)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    try:
        return _written(kind, request, context)
    except RefusalError as refusal:
        if (
            refusal.code == AnnotationCodes.ANNOTATIONS_MAY_BE_READ
            and not request.allow_annotation_readers
            and _is_accepted(
                kind, replace(request, allow_annotation_readers=True), context
            )
        ):
            refusal.suggestion = (
                "If nothing changes what it does because of the type, set the option "
                f"{ALLOW_ANNOTATION_READERS_OPTION} (--allow-annotation-readers)."
            )
        raise


def _written(
    kind: Callable[[WritingAnnotations], KindOfWriting],
    request: AnnotationRequest,
    context: AnalyzedWorkspace,
) -> Success:
    workspace = context.workspace
    refactoring = WritingAnnotations(context, request, kind)
    edits = refactoring.edits()
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    refactoring.check_result(new_workspace)
    warnings_ = tuple(dict.fromkeys(refactoring.warnings))
    return Success(workspace.root_text, tuple(edits), warnings_)


def _is_accepted(
    kind: Callable[[WritingAnnotations], KindOfWriting],
    request: AnnotationRequest,
    context: AnalyzedWorkspace,
) -> bool:
    try:
        _written(kind, request, context)
    except RefusalError:
        return False
    return True


class WritingAnnotations:
    """What Add Type Annotation and Change Type Annotation have in common."""

    def __init__(
        self,
        context: AnalyzedWorkspace,
        request: AnnotationRequest,
        kind: Callable[[WritingAnnotations], KindOfWriting],
    ) -> None:
        self.context = context
        self.file = context.file(request.file)
        self.module = context.bindings.module_of_file(self.file.path)
        self.allow_readers = request.allow_annotation_readers
        self.warnings: list[RefactoringWarning] = []
        self.kind = kind(self)
        self.target = self._target_at(self.file.offset_of_position(request.position))
        self.annotations = [
            self._annotation(node, text)
            for node, text in self.kind.wanted_annotations(request)
        ]
        for annotation in self.annotations:
            self.kind.check_can_be_annotated(annotation.node)
        self.type_imports = TypeImports(
            context,
            self.file,
            request.type_imports,
            {name for one in self.annotations for name in _names_in(one.type)},
            self.location(self.target),
        )

    def location(self, node: ast.AST) -> Location:
        return self.file.location_of_node(node)

    # ---- what gets a type --------------------------------------------------------------------------------------

    def _target_at(self, offset: int) -> Annotated:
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
            statement = self.kind.assignment_to(node)
            if statement is not None:
                return statement
        raise RefusalError(
            AnnotationCodes.NOT_ANNOTATABLE,
            "The cursor is not on something that can get a type: the name of a function in its def, a parameter there, or "
            "the only target of an assignment, a name or an attribute.",
            self.file.location_of_offsets(offset, offset),
        )

    def wanted_annotations_of(
        self, request: AnnotationRequest, type_when_none_is_given: Callable[[], str]
    ) -> Iterator[tuple[Annotated, str]]:
        """What gets a type, and its text; `type_when_none_is_given` refuses where there is none."""
        if request.types:
            yield from self.wanted_annotations_by_name(request)
        elif request.type is not None:
            yield self.target, request.type
        else:
            yield self.target, type_when_none_is_given()

    def target_and_parent_of(self, node: ast.AST) -> tuple[ast.AST, ast.AST | None]:
        """The outermost attribute that the node is part of, or the node, and what has it."""
        parent = self.context.parents.of(self.file, node)
        while isinstance(parent, ast.Attribute):
            node, parent = parent, self.context.parents.of(self.file, parent)
        return node, parent

    def wanted_annotations_by_name(
        self, request: AnnotationRequest
    ) -> Iterator[tuple[Annotated, str]]:
        target = self.target
        if not isinstance(target, FUNCTIONS) or request.type is not None:
            raise RefusalError(
                AnnotationCodes.NOT_ANNOTATABLE,
                "Several types are for one function: put the cursor on its name, and give the type of the returned "
                f"value as {RETURN}.",
                self.location(target),
            )
        parameters: dict[str, Annotated] = {
            parameter.arg: parameter
            for parameter, _ in _parameters_with_defaults(target.args)
        }
        for name, text in request.types:
            found = target if name == RETURN else parameters.get(name.lstrip("*"))
            if found is None:
                raise RefusalError(
                    AnnotationCodes.NOT_ANNOTATABLE,
                    f"{target.name} has no parameter {name}.",
                    self.location(target),
                )
            yield found, text

    def _annotation(self, node: Annotated, text: str) -> Annotation:
        text = text.strip()
        return Annotation(node, text, self._parsed_type(node, text))

    def _parsed_type(self, target: ast.AST, text: str) -> ast.expr:
        parsed = _parsed(text)
        if parsed is None or not _is_made_of_types(parsed):
            raise RefusalError(
                AnnotationCodes.TYPE_NOT_SUPPORTED,
                f"{text!r} is not a type of names, attributes, subscripts, `|`, literals, and quoted types, in one line.",
                self.location(target),
            )
        return parsed

    def check_nothing_reads_function(self, function: FunctionNode) -> None:
        [symbol] = [
            occurrence.symbol
            for occurrence in self.module.occurrences_of_node(function)
            if occurrence.role is OccurrenceRole.DEFINITION
        ]
        self.check_readers(
            AnnotationReaders(self.context).readers_of_function(
                self.file, function, symbol
            ),
            f"may read the annotations of {function.name}, and do something else when it has them.",
        )

    def check_readers(self, readers: Iterator[Reader], what_they_may_do: str) -> None:
        """Refuses for the first reader, or warns about each that the caller vouches for."""
        for reader in readers:
            message = f"{reader.what} {what_they_may_do}"
            if self.allow_readers and not reader.certainly_uses_the_types:
                self.warnings.append(
                    RefactoringWarning(
                        ANNOTATION_READER_ASSUMED_WARNING, message, reader.where
                    )
                )
                continue
            suggestion = None
            if self.allow_readers:
                suggestion = f"{ALLOW_ANNOTATION_READERS_OPTION} does not help here, since this exists to use the types."
            raise RefusalError(
                AnnotationCodes.ANNOTATIONS_MAY_BE_READ,
                message,
                reader.where,
                suggestion,
            )

    def why_not_outside_a_function(
        self, holder: ast.AST, target: ast.expr
    ) -> str | None:
        if isinstance(target, ast.Attribute):
            return "Outside a function, only a name can get a type here."
        if not isinstance(holder, ast.Module):
            return (
                "In the body of a class, a variable with a type can be a field, as for @dataclass; that is not supported "
                "yet."
            )
        self.check_readers(
            AnnotationReaders(self.context).readers_of_module(self.file),
            "may see that the module has annotations.",
        )
        return None

    def scope_around(self, node: ast.AST) -> ast.AST:
        parent = self.context.parents.of(self.file, node)
        while parent is not None and not isinstance(
            parent, (*FUNCTIONS, ast.ClassDef, ast.Module)
        ):
            parent = self.context.parents.of(self.file, parent)
        assert parent is not None
        return parent

    # ---- the change --------------------------------------------------------------------------------------------

    def edits(self) -> list[TextEdit]:
        edits = [self.kind.edit_of(annotation) for annotation in self.annotations]
        edits += self.type_imports.edits()
        return sorted(edits, key=lambda edit: edit.start)

    def edit(self, start: int, end: int, text: str) -> TextEdit:
        return self.context.workspace.edit(self.file.path, start, end, text)

    # ---- the result --------------------------------------------------------------------------------------------

    def check_result(self, new_workspace: Workspace) -> None:
        new_file = new_workspace.file(self.file.path)
        self._check_only_annotations_are_new(new_file)
        new_context = AnalyzedWorkspace(new_workspace, analyze_workspace(new_workspace))
        self.type_imports.check_never_run(new_context, new_file)
        added = self._added_annotations(new_file)
        for annotation, new in zip(self.annotations, added):
            check = CheckOfNames(new_context, new_file, self, annotation)
            check.check_names(new)
            if self.is_evaluated(annotation.node):
                check.check_evaluation(new)
            elif self.warnings and self._is_evaluated_when_it_is_read(annotation.node):
                check.check_reader_can_evaluate(new)
        self._warn_that_evaluating_fails(new_context, new_file)

    def _warn_that_evaluating_fails(
        self, new_context: AnalyzedWorkspace, new_file: SourceFile
    ) -> None:
        names = sorted(
            {
                name
                for annotation in self.annotations
                for name in _names_in(annotation.type)
                if is_only_for_type_checkers(new_context, new_file, name)
            }
        )
        if names:
            why = f" Evaluating the type fails there, as typing.get_type_hints does, since only type checkers import {', '.join(names)}."
            self.warnings = [
                replace(warning, message=warning.message + why)
                for warning in self.warnings
            ]

    def is_evaluated(self, node: Annotated) -> bool:
        """Python evaluates the annotation when it runs the statement."""
        return (
            not self.context.workspace.target.evaluates_annotations_lazily
            and self._is_code(node)
        )

    def _is_evaluated_when_it_is_read(self, node: Annotated) -> bool:
        return (
            self.context.workspace.target.evaluates_annotations_lazily
            and self._is_code(node)
        )

    def _is_code(self, node: Annotated) -> bool:
        """Python neither ignores the annotation nor keeps it as a string."""
        is_local = isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(
            self.scope_around(node), FUNCTIONS
        )
        return not (has_the_future_import(self.file) or is_local)

    def _added_annotations(self, new_file: SourceFile) -> list[ast.expr]:
        """The new nodes, found by their order, as the trees are equal but for the annotations."""
        old, new = _annotatable(self.file.tree), _annotatable(new_file.tree)
        place = {id(node): index for index, node in enumerate(old)}
        return [
            _annotation_of(new[place[id(annotation.node)]])
            for annotation in self.annotations
        ]

    def _check_only_annotations_are_new(self, new_file: SourceFile) -> None:
        copies = MatchingNodes()
        expected = copies.add_copy_of(self.file.tree)
        for annotation in self.annotations:
            self.kind.put_in(copies, annotation)
        self.type_imports.put_in(copies, expected)
        if syntax_trees.dump(expected) != syntax_trees.dump(new_file.tree):
            raise RefusalError(
                RefusalCodes.INTERNAL_VERIFICATION_FAILED,
                f"{self.file.path} changed in a way other than adding the types and their imports.",
            )

    def put_in(self, copies: MatchingNodes, annotation: Annotation) -> None:
        """Gives the copy of the node its type."""
        node = copies.of(annotation.node)
        if isinstance(node, (ast.arg, ast.AnnAssign)):
            node.annotation = annotation.type
        elif isinstance(node, FUNCTIONS):
            node.returns = annotation.type


class CheckOfNames:
    """Whether the names in a type, as it is in the new file, are known, and certain to be bound when it is evaluated."""

    def __init__(
        self,
        context: AnalyzedWorkspace,
        file: SourceFile,
        refactoring: WritingAnnotations,
        annotation: Annotation,
    ) -> None:
        self.context = context
        self.file = file
        self.refactoring = refactoring
        self.annotation = annotation
        self.location = refactoring.file.location_of_node(annotation.node)

    def check_syntax(self, type_: ast.expr) -> None:
        if not _is_made_of_types(type_):
            raise self._not_supported(
                f"{self.annotation.text} is not a type of names, attributes, subscripts, `|`, literals, and quoted types."
            )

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
                raise self._nothing_binds(node.id)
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
        if quoted is None or not _is_made_of_types(quoted):
            raise self._not_supported(f"{text!r} is not a type.")
        names = self.context.bindings.module_of_file(self.file.path).module_level_names
        builtins = self.context.workspace.target.global_names("builtins")
        for node in _parts(quoted):
            if isinstance(node, ast.Name) and not (
                node.id in names or node.id in builtins
            ):
                raise self._nothing_binds(node.id)

    def _nothing_binds(self, name: str) -> RefusalError:
        return self._not_supported(
            f"Nothing in the file binds {name}.", _GIVE_THE_IMPORT
        )

    def _not_supported(
        self, message: str, suggestion: str = "Give a type whose names the module has."
    ) -> RefusalError:
        return RefusalError(
            AnnotationCodes.TYPE_NOT_SUPPORTED,
            message,
            self.location,
            f"{suggestion} {THE_TYPE_IS_NOT_CHECKED}",
        )

    def check_evaluation(self, new: ast.expr) -> None:
        if isinstance(new, ast.Constant):
            return
        for node in _evaluated_parts(new):
            why = None
            if isinstance(node, ast.Name):
                occurrence = self._occurrence_of(node)
                if occurrence.alternatives:
                    why = f"{node.id} may be one of several things"
                elif is_only_for_type_checkers(self.context, self.file, node.id):
                    why = f"only type checkers import {node.id}"
                elif (
                    occurrence.symbol.kind is not SymbolKind.BUILTIN
                    and not module_binds_type_before(
                        self.context, occurrence.symbol, self._statement_with(new)
                    )
                ):
                    why = f"{node.id} is not certainly bound by then, once and for good"
            elif isinstance(node, ast.Attribute):
                why = self._why_attribute_may_fail(node)
            if (
                why is None
                and self.refactoring.warnings
                and isinstance(node, ast.Name)
                and self._may_be_answered_by_a_metaclass(node)
            ):
                why = f"a metaclass may give {node.id} another meaning in the body of its class"
            if why is not None:
                raise self._may_fail(why)
        if not can_annotate_a_field(self.context, self.file, new):
            version = name_of(self.context.workspace.target.version)
            raise self._may_fail(
                f"{self.annotation.text} is not known to be a type that Python {version} can evaluate"
            )

    def check_reader_can_evaluate(self, new: ast.expr) -> None:
        """Since Python 3.14, also a reader that ignores the type fails when the names in it are not there."""
        for node in _evaluated_parts(new):
            if isinstance(node, ast.Name) and is_only_for_type_checkers(
                self.context, self.file, node.id
            ):
                raise RefusalError(
                    AnnotationCodes.ANNOTATION_MAY_FAIL,
                    f"Python evaluates the type when something reads the annotations, as {self.refactoring.warnings[0].message.partition(' may ')[0]} "
                    f"may, and only type checkers import {node.id}.",
                    self.location,
                    _QUOTE_IT,
                )

    def _may_be_answered_by_a_metaclass(self, name: ast.Name) -> bool:
        """Without `allowAnnotationReaders`, such a class is refused already for what may read its annotations."""
        return (
            lookup_in_a_class_that_may_not_be_plain(
                self.context, [self._occurrence_of(name)]
            )
            is not None
        )

    def _statement_with(self, annotation: ast.expr) -> ast.stmt:
        """The statement that evaluates the annotation when it runs."""
        node: ast.AST | None = annotation
        while node is not None and not isinstance(node, ast.stmt):
            node = self.context.parents.of(self.file, node)
        assert node is not None
        return node

    def _why_attribute_may_fail(self, node: ast.Attribute) -> str | None:
        origin = origin_of_expression(self.context, self.file, node)
        if origin is not None and origin.kind is SymbolKind.BUILTIN:
            if self.context.bindings.meanings.builtin_may_be_replaced(origin.name):
                return f"code may delete or replace builtins.{origin.name}"
            return None
        if origin is None or origin.kind is not SymbolKind.EXTERNAL:
            return f"{node.attr} is an attribute that is not certainly there by then"
        if standard_object(self.context, origin) is None:
            return f"{origin.module}.{origin.name} is not from the standard library"
        target = self.context.workspace.target
        name = origin.name.partition(".")[0]
        if name not in target.global_names(origin.module) or target.reading_it_warns(
            origin.module, name
        ):
            return f"{origin.module} computes {origin.name} when it is read"
        return None

    def _may_fail(self, why: str) -> RefusalError:
        return RefusalError(
            AnnotationCodes.ANNOTATION_MAY_FAIL,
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


def _is_made_of_types(type_: ast.expr) -> bool:
    return all(isinstance(node, _PARTS_OF_A_TYPE) for node in _parts(type_))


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


def _names_in(type_: ast.expr) -> Iterator[str]:
    """Also those in quoted types."""
    for node in _parts(type_):
        if isinstance(node, ast.Name):
            yield node.id
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            quoted = _parsed(node.value)
            if quoted is not None:
                yield from _names_in(quoted)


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


def _type_imports_option(options: dict[str, object]) -> tuple[str, ...]:
    value = options.get(TYPE_IMPORTS_OPTION, [])
    if not isinstance(value, list) or not all(isinstance(text, str) for text in value):
        raise ValueError(
            f'the option "{TYPE_IMPORTS_OPTION}" is a list of import statements.'
        )
    return tuple(value)


def _types_option(options: dict[str, object]) -> tuple[tuple[str, str], ...]:
    value = options.get(TYPES_OPTION, {})
    if not isinstance(value, dict) or not all(
        isinstance(text, str) for text in value.values()
    ):
        raise ValueError(
            f'the option "{TYPES_OPTION}" is an object with a type for each name of a parameter, or "{RETURN}".'
        )
    return tuple((str(name), str(text)) for name, text in value.items())


_Request = TypeVar("_Request", bound=AnnotationRequest)


def request_from_options(
    request_class: type[_Request], location: Location, options: dict[str, object]
) -> _Request:
    return request_class(
        location.file,
        location.start,
        location.selection_pattern,
        type=_text_option(options, TYPE_OPTION),
        types=_types_option(options),
        allow_annotation_readers=true_or_false_option(
            options, ALLOW_ANNOTATION_READERS_OPTION
        ),
        type_imports=_type_imports_option(options),
    )


def add_command_line_options_of_both(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--type-import",
        action="append",
        default=[],
        metavar="IMPORT",
        help="an import statement that the types need, such as 'from shop import Order', to write where it never runs: "
        "under `if TYPE_CHECKING:`; may be repeated",
    )
    command.add_argument(
        "--allow-annotation-readers",
        action="store_true",
        help="go on although something may read the type while the program runs, taking your word that nothing changes "
        "what it does because of it; this can change behavior",
    )


_NAMED_TYPE = re.compile(r"^(\*{0,2}\w+)\s*=(?!=)\s*(.*)$", re.DOTALL)


def request_from_command_line(
    request_class: type[_Request], location: Location, arguments: argparse.Namespace
) -> _Request:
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
    return request_class(
        location.file,
        location.start,
        location.selection_pattern,
        type=unnamed[0] if unnamed else None,
        types=tuple((name, text) for name, text in named),
        allow_annotation_readers=arguments.allow_annotation_readers,
        type_imports=tuple(arguments.type_import),
    )
