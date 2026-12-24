"""Whether a parameter's annotation can become the annotation of a dataclass field.

`@dataclass` looks at the annotation of each field: `ClassVar`, `InitVar`, and `KW_ONLY`, under any name, mean something
else than a field. It also evaluates the annotation, which Python 3.14 and later do not do for that of a parameter.
So only annotations are accepted whose objects are all known, and which can be evaluated without running code of the
program.
"""

from __future__ import annotations

import ast
import typing
import warnings
from typing import Any

from riktigrefactor import syntax_trees
from riktigrefactor.class_namespaces import origin_of_expression, standard_object
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_in_strings import global_may_be_rebound
from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.workspace import SourceFile

_NAMES_WITH_A_MEANING_TO_DATACLASS = {"ClassVar", "InitVar", "KW_ONLY"}
_DECORATORS_THAT_GIVE_A_CLASS = {
    ("dataclasses", "dataclass"),
    ("enum", "unique"),
    ("functools", "total_ordering"),
    ("typing", "final"),
    ("typing", "runtime_checkable"),
}
_METHODS_OF_A_METACLASS_THAT_AN_ANNOTATION_MAY_CALL = (
    "__or__",
    "__ror__",
    "__hash__",
    "__eq__",
)


class _NotKnownToBePlainError(Exception):
    pass


class _ClassOfTheProgram:
    """Stands for a class of the workspace in an annotation that is evaluated here."""


def can_annotate_a_field(
    context: AnalyzedWorkspace, file: SourceFile, annotation: ast.expr
) -> bool:
    evaluation = _Evaluation(context)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if isinstance(annotation, ast.Constant) and isinstance(
                annotation.value, str
            ):
                evaluation.check_string(file, annotation.value)
            elif isinstance(evaluation.value_of(file, annotation, True), str):
                return False
    except Exception:  # the evaluation of a wrong annotation, such as `List[int, int]`, can raise anything
        return False
    return True


class _Evaluation:
    def __init__(self, context: AnalyzedWorkspace) -> None:
        self.context = context

    def check_string(self, file: SourceFile, text: str) -> None:
        """`@dataclass` looks up only the name that a string starts with, in the module."""
        node = syntax_trees.parse(text.strip(), mode="eval").body
        while isinstance(node, (ast.Subscript, ast.BinOp)):
            node = node.value if isinstance(node, ast.Subscript) else node.left
        if isinstance(node, ast.Constant) and node.value is None:
            return
        if not isinstance(node, ast.Name):
            raise _NotKnownToBePlainError
        bindings = self.context.bindings
        module_global = Symbol(SymbolKind.BINDING, file.module_key, (), node.id)
        if bindings.occurrences_of(module_global):
            self._object_of(bindings.meanings.of_symbol(module_global).certain, True)
        elif bindings.module_of_file(
            file.path
        ).dynamic_name_uses or global_may_be_rebound(self.context, module_global):
            raise _NotKnownToBePlainError

    def value_of(self, file: SourceFile, node: ast.expr, is_alone: bool = False) -> Any:
        """The object that the annotation gives, with `_ClassOfTheProgram` for a class of the workspace. When it
        `is_alone`, not a part of another annotation, evaluating it calls no method of it.
        """
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, (ast.Name, ast.Attribute)):
            origin = origin_of_expression(self.context, file, node)
            return self._object_of(origin, is_alone)
        if isinstance(node, ast.Subscript):
            generic = self.value_of(file, node.value)
            if generic is _ClassOfTheProgram:
                raise _NotKnownToBePlainError  # it may have a `__class_getitem__`
            return generic[self.value_of(file, node.slice)]
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return self.value_of(file, node.left) | self.value_of(file, node.right)
        if isinstance(node, ast.Tuple):
            return tuple(self.value_of(file, item) for item in node.elts)
        if isinstance(node, ast.List):
            return [self.value_of(file, item) for item in node.elts]
        raise _NotKnownToBePlainError

    def _object_of(self, origin: Symbol | None, is_alone: bool) -> Any:
        if origin is None:
            raise _NotKnownToBePlainError
        if origin.kind is not SymbolKind.BINDING:
            found = standard_object(origin)
            is_special = (
                origin.name.rpartition(".")[2] in _NAMES_WITH_A_MEANING_TO_DATACLASS
            )
            if found is None or is_special:
                raise _NotKnownToBePlainError
            return found
        file, node = self._only_binding_of(origin)
        if isinstance(node, ast.ClassDef):
            if not self._is_given_by_its_decorators(file, node):
                raise _NotKnownToBePlainError
            if not is_alone and not self._has_a_plain_metaclass(file, node):
                raise _NotKnownToBePlainError
            return _ClassOfTheProgram
        return self._value_of_alias(file, node, is_alone)

    def _only_binding_of(self, origin: Symbol) -> tuple[SourceFile, ast.AST]:
        bindings = self.context.bindings
        found = bindings.binding_occurrences_of(origin)
        if (
            len(found) != 1
            or not origin.is_module_global
            or global_may_be_rebound(self.context, origin)
        ):
            raise _NotKnownToBePlainError
        return self.context.file(found[0].file), found[0].node

    def _is_given_by_its_decorators(
        self, file: SourceFile, class_node: ast.ClassDef
    ) -> bool:
        for decorator in class_node.decorator_list:
            function = decorator.func if isinstance(decorator, ast.Call) else decorator
            origin = origin_of_expression(self.context, file, function)
            if (
                origin is None
                or (origin.module, origin.name) not in _DECORATORS_THAT_GIVE_A_CLASS
            ):
                return False
        return True

    def _has_a_plain_metaclass(
        self, file: SourceFile, class_node: ast.ClassDef
    ) -> bool:
        if class_node.keywords:
            return False
        for base in class_node.bases:
            generic = base.value if isinstance(base, ast.Subscript) else base
            origin = origin_of_expression(self.context, file, generic)
            if origin is None:
                return False
            if origin.kind is SymbolKind.BINDING:
                base_file, base_node = self._only_binding_of(origin)
                if not isinstance(
                    base_node, ast.ClassDef
                ) or not self._has_a_plain_metaclass(base_file, base_node):
                    return False
            elif not _is_class_with_a_plain_metaclass(standard_object(origin)):
                return False
        return True

    def _value_of_alias(self, file: SourceFile, name: ast.AST, is_alone: bool) -> Any:
        """The value of `name` in `name = value`, or `name: TypeAlias = value`."""
        assignment = self.context.parents.of(file, name)
        if isinstance(assignment, ast.Assign):
            is_only_target = assignment.targets == [name]
        else:
            is_only_target = (
                isinstance(assignment, ast.AnnAssign) and assignment.target is name
            )
        if not is_only_target or assignment.value is None:
            raise _NotKnownToBePlainError
        value = assignment.value
        if isinstance(value, ast.Call):
            origin = origin_of_expression(self.context, file, value.func)
            made_by = None if origin is None else (origin.module, origin.name)
            if made_by == ("typing", "TypeVar"):
                return typing.TypeVar("T")
            if made_by == ("typing", "NewType"):
                return typing.NewType("N", int)
            raise _NotKnownToBePlainError
        return self.value_of(file, value, is_alone)


def _is_class_with_a_plain_metaclass(found: object) -> bool:
    if found is typing.Generic:
        return True
    return isinstance(found, type) and not any(
        name in vars(metaclass)
        for metaclass in type(found).__mro__
        if metaclass not in (type, object)
        for name in _METHODS_OF_A_METACLASS_THAT_AN_ANNOTATION_MAY_CALL
    )
