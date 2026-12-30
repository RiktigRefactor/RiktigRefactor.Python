"""Whether a parameter's annotation can become the annotation of a dataclass field.

`@dataclass` looks at the annotation of each field: `ClassVar`, `InitVar`, and `KW_ONLY`, under any name, mean something
else than a field. It also evaluates the annotation, which Python 3.14 and later do not do for that of a parameter.
So only annotations are accepted whose objects are all known, and which can be evaluated without running code of the
program.
"""

from __future__ import annotations

import ast
import warnings

from riktigrefactor import syntax_trees
from riktigrefactor.class_namespaces import origin_of_expression, standard_object
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_in_strings import global_may_be_rebound
from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.standard_object import OBJECT, TYPE, Expression, StandardObject
from riktigrefactor.target_python import Target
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


def can_annotate_a_field(
    context: AnalyzedWorkspace, file: SourceFile, annotation: ast.expr
) -> bool:
    evaluation = _Evaluation(context)
    try:
        if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                evaluation.check_string(file, annotation.value)
            return True
        expression = evaluation.expression_for(file, annotation, True)
    except Exception:  # also from a string that does not parse
        return False
    return context.workspace.target.gives_an_annotation(expression)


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

    def expression_for(
        self, file: SourceFile, node: ast.expr, is_alone: bool = False
    ) -> Expression:
        """The annotation as `Target.gives_an_annotation` takes it, without names of the workspace. When it `is_alone`,
        not a part of another annotation, evaluating it calls no method of it.
        """
        if isinstance(node, ast.Constant):
            return "constant", node.value
        if isinstance(node, (ast.Name, ast.Attribute)):
            origin = origin_of_expression(self.context, file, node)
            return self._object_of(origin, is_alone)
        if isinstance(node, ast.Subscript):
            return (
                "subscript",
                self.expression_for(file, node.value),
                self.expression_for(file, node.slice),
            )
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return (
                "or",
                self.expression_for(file, node.left),
                self.expression_for(file, node.right),
            )
        if isinstance(node, ast.Tuple):
            return ("tuple", *(self.expression_for(file, item) for item in node.elts))
        if isinstance(node, ast.List):
            return ("list", *(self.expression_for(file, item) for item in node.elts))
        raise _NotKnownToBePlainError

    def _object_of(self, origin: Symbol | None, is_alone: bool) -> Expression:
        if origin is None:
            raise _NotKnownToBePlainError
        if origin.kind is not SymbolKind.BINDING:
            found = standard_object(self.context, origin)
            is_special = (
                origin.name.rpartition(".")[2] in _NAMES_WITH_A_MEANING_TO_DATACLASS
            )
            if found is None or is_special:
                raise _NotKnownToBePlainError
            return "standard object", found.module, found.path
        file, node = self._only_binding_of(origin)
        if isinstance(node, ast.ClassDef):
            if not self._is_given_by_its_decorators(file, node):
                raise _NotKnownToBePlainError
            if not is_alone and not self._has_a_plain_metaclass(file, node):
                raise _NotKnownToBePlainError
            return ("class of the program",)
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
            elif not _is_class_with_a_plain_metaclass(
                self.context.workspace.target, standard_object(self.context, origin)
            ):
                return False
        return True

    def _value_of_alias(
        self, file: SourceFile, name: ast.AST, is_alone: bool
    ) -> Expression:
        """The value of `name` in `name = value`, or `name: TypeAlias = value`."""
        assignment = self.context.parents.of(file, name)
        value: ast.expr | None = None
        if isinstance(assignment, ast.Assign):
            if assignment.targets == [name]:
                value = assignment.value
        elif isinstance(assignment, ast.AnnAssign) and assignment.target is name:
            value = assignment.value
        if value is None:
            raise _NotKnownToBePlainError
        if isinstance(value, ast.Call):
            origin = origin_of_expression(self.context, file, value.func)
            made_by = None if origin is None else (origin.module, origin.name)
            if made_by == ("typing", "TypeVar"):
                return ("TypeVar",)
            if made_by == ("typing", "NewType"):
                return ("NewType",)
            raise _NotKnownToBePlainError
        return self.expression_for(file, value, is_alone)


def _is_class_with_a_plain_metaclass(
    target: Target, found: StandardObject | None
) -> bool:
    if found is None or not found.is_class:
        return False
    if (found.module, found.path) == ("typing", "Generic"):
        return True
    return not any(
        name in target.names_in_class_body(metaclass)
        for metaclass in target.mro_of(target.metaclass_of(found))
        if metaclass not in (TYPE, OBJECT)
        for name in _METHODS_OF_A_METACLASS_THAT_AN_ANNOTATION_MAY_CALL
    )
