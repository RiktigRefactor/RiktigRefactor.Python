"""Families of classes, and which objects certainly belong to one.

A family is a class with all the classes of the workspace that it is related to through base classes, in either
direction. Every base class is in the family, or is one of the standard library whose names are known, so the methods that
an object of the family has are those of the family and of these base classes, and nothing else.

`ClassFamilies.family_of_receiver` proves what `x` in `x.name` is. That rests on every object that a method of the family
gets as `self` being of the family, and on no code making a subclass that this does not see. So `why_open` finds each
mention of a class, of `cls`, and of `super()` that is not known to keep the class and its plain functions to itself.
That covers code that names them; reflection.py finds the code that can get them in another way.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from typing import FrozenSet

from riktigrefactor import newer_syntax
from riktigrefactor.class_namespaces import origin_of_expression, standard_object
from riktigrefactor.closed_classes import (
    METHODS_RECEIVING_THE_CLASS,
    look_for_unseen_subclasses,
    method_whose_first_parameter_is,
    symbol_of_class,
    why_a_class_may_have_unseen_subclasses,
)
from riktigrefactor.decorators_of_methods import Made, what_decorators_make
from riktigrefactor.dynamic_access import AnalyzedWorkspace, attribute_names_in_call
from riktigrefactor.names_given_to_test_cases import where_test_gets_a_computed_name
from riktigrefactor.names_in_strings import (
    global_may_be_rebound,
    look_for_paths_naming_globals,
)
from riktigrefactor.names_of_standard_bases import (
    WORDS_THAT_CHANGE_WHAT_UNITTEST_FINDS,
    is_enumeration,
    is_exception,
    is_test_case,
    may_be_used_by_standard_base,
    names_of_standard_base,
)
from riktigrefactor.protocol import Location
from riktigrefactor.reflection import (
    decorates_for_pytest,
    imports_other_packages,
    is_a_file_of_the_workspace_too,
    is_standard_module,
)
from riktigrefactor.semantics import (
    BINDING_ROLES,
    Occurrence,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
    is_dunder_name,
)
from riktigrefactor.spelled_names import words_of_code
from riktigrefactor.standard_object import StandardObject
from riktigrefactor.strings_as_types import (
    is_in_a_type_hint,
    places_of_strings_in_type_hints,
    string_annotation_naming,
    string_used_as_a_type_naming,
)
from riktigrefactor.type_hints import NotKnown, TypeHints
from riktigrefactor.workspace import SourceFile

_FUNCTION_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_HOOKS_THAT_CHANGE_WHAT_A_CLASS_IS = {
    "__class_getitem__",
    "__delattr__",
    "__getattr__",
    "__getattribute__",
    "__init_subclass__",
    "__setattr__",
    "__slots__",
}
_BUILTINS_MAKING_BUILTIN_VALUES = {
    "ascii",
    "bin",
    "bool",
    "bytes",
    "chr",
    "dict",
    "float",
    "format",
    "frozenset",
    "hex",
    "int",
    "len",
    "list",
    "oct",
    "ord",
    "range",
    "repr",
    "set",
    "sorted",
    "str",
    "tuple",
}
_LITERALS = (
    ast.Constant,
    ast.JoinedStr,
    ast.Tuple,
    ast.List,
    ast.Set,
    ast.Dict,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)
_ATTRIBUTES_THAT_ONLY_DESCRIBE_A_CLASS = {
    "__doc__",
    "__module__",
    "__name__",
    "__qualname__",
}
_ROLES_THAT_ONLY_NAME_A_CLASS = {
    OccurrenceRole.DEFINITION,
    OccurrenceRole.IMPORT_BINDING,
    OccurrenceRole.IMPORT_SOURCE_NAME,
}


@dataclass(frozen=True)
class ClassDefinition:
    symbol: Symbol
    file: SourceFile
    node: ast.ClassDef

    @property
    def location(self) -> Location:
        return self.file.location_of_node(self.node)


Family = FrozenSet[Symbol]  # of its classes


def _is_plain_literal(file: SourceFile, node: ast.expr) -> bool:
    return isinstance(node, _LITERALS) and not isinstance(node, ast.JoinedStr)


def without_subscript(node: ast.expr) -> ast.expr:
    return node.value if isinstance(node, ast.Subscript) else node


def class_named(
    context: AnalyzedWorkspace, origin: Symbol
) -> tuple[SourceFile, ast.ClassDef] | None:
    found = context.bindings.binding_occurrences_of(origin)
    if len(found) == 1 and isinstance(found[0].node, ast.ClassDef):
        return context.file(found[0].file), found[0].node
    return None


def classes_below(
    context: AnalyzedWorkspace, class_node: ast.ClassDef
) -> list[tuple[SourceFile, ast.ClassDef]]:
    """Those that are, or may be, subclasses."""
    others = [
        (file, node, _bases_in_workspace(context, file, node))
        for file in context.workspace.files.values()
        for node in ast.walk(file.tree)
        if isinstance(node, ast.ClassDef) and node is not class_node
    ]
    below: list[tuple[SourceFile, ast.ClassDef]] = []
    found = {class_node}
    while found:
        above = found
        new = [
            (file, node)
            for file, node, bases in others
            if bases is None or not above.isdisjoint(bases)
        ]
        found = {node for _, node in new}
        others = [other for other in others if other[1] not in found]
        below += new
    return below


def _bases_in_workspace(
    context: AnalyzedWorkspace, file: SourceFile, class_node: ast.ClassDef
) -> list[ast.ClassDef] | None:
    """None when one of them may be any class."""
    bases: list[ast.ClassDef] = []
    for base in class_node.bases:
        value = base.value if isinstance(base, ast.Subscript) else base
        origin = origin_of_expression(context, file, value)
        if origin is None:
            return None
        if origin.kind in (SymbolKind.BUILTIN, SymbolKind.EXTERNAL):
            continue
        definition = class_named(context, origin)
        if definition is None:
            return None
        bases.append(definition[1])
    return bases


class ClassFamilies:
    """With `trusts_type_hints`, a class that an annotation names is not open for that, and `type_hints` says what else
    an object is.
    """

    def __init__(
        self, context: AnalyzedWorkspace, *, trusts_type_hints: bool = False
    ) -> None:
        self.context = context
        self.bindings = context.bindings
        self.definitions: dict[Symbol, list[ClassDefinition]] = {}
        for module in context.bindings.modules.values():
            for scope in module.scopes:
                if scope.kind is ScopeKind.CLASS:
                    symbol = symbol_of_class(context, module.file, scope.class_node)
                    self.definitions.setdefault(symbol, []).append(
                        ClassDefinition(symbol, module.file, scope.class_node)
                    )
        self._related: dict[Symbol, set[Symbol]] = {
            symbol: set() for symbol in self.definitions
        }
        for symbol, definitions in self.definitions.items():
            for definition in definitions:
                for base in self._classes_mentioned_in_bases(definition):
                    self._related[symbol].add(base)
                    self._related[base].add(symbol)
        self._why_open: dict[Family, list[tuple[str, Location]]] = {}
        self._standard_bases: dict[
            Family, list[tuple[ClassDefinition, StandardObject]]
        ] = {}
        self._why_not_understood: dict[Family, tuple[str, Location] | None] = {}
        self.type_hints = TypeHints(self) if trusts_type_hints else None

    def _classes_mentioned_in_bases(
        self, definition: ClassDefinition
    ) -> Iterator[Symbol]:
        for base in definition.node.bases:
            for node in ast.walk(base):
                if isinstance(node, (ast.Name, ast.Attribute)):
                    meaning = self.bindings.meanings.of_expression(
                        definition.file, node
                    )
                    yield from meaning.possible & self.definitions.keys()

    # ---- the classes of a family ----

    def family_of(self, class_symbol: Symbol) -> Family:
        found = {class_symbol}
        pending = [class_symbol]
        while pending:
            for related in self._related[pending.pop()] - found:
                found.add(related)
                pending.append(related)
        return frozenset(found)

    def family_of_class(self, file: SourceFile, class_node: ast.ClassDef) -> Family:
        return self.family_of(symbol_of_class(self.context, file, class_node))

    def members(self, family: Family) -> list[ClassDefinition]:
        return sorted(
            (d for symbol in family for d in self.definitions[symbol]),
            key=lambda d: (d.file.path, d.file.start_offset(d.node)),
        )

    def bindings_in_class(self, member: ClassDefinition, name: str) -> list[Occurrence]:
        """Every occurrence of the name as a name of the class body, also one that only may be."""
        scope = self.bindings.module_of_file(member.file.path).existing_scope_of(
            member.node
        )
        if name not in scope.bound_names:
            return []
        symbol = Symbol(SymbolKind.BINDING, member.symbol.module, scope.path, name)
        return [
            o
            for o in self.bindings.occurrences_in_file(member.file.path)
            if symbol in (o.symbol, *o.alternatives)
        ]

    def why_not_understood(self, family: Family) -> tuple[str, Location] | None:
        """What in the class statements keeps the methods of the objects from being those that the classes define."""
        if family not in self._why_not_understood:
            look_for_paths_naming_globals(self.context, family)
            self._why_not_understood[family] = next(
                (
                    (f"{member.node.name} {why}", member.location)
                    for member in self.members(family)
                    for why in [self._why_class_is_not_understood(member)]
                    if why is not None
                ),
                None,
            )
        return self._why_not_understood[family]

    def _why_class_is_not_understood(self, member: ClassDefinition) -> str | None:
        node = member.node
        scope = member.symbol.scope
        is_in_a_function = bool(scope) and scope[-1].kind is ScopeKind.FUNCTION
        if node not in member.file.tree.body and not is_in_a_function:
            return "is not defined at the top level of the module or in a function"
        if any(not self._is_known_base(member.file, base) for base in node.bases):
            return "has a base class that is not known, which may define or look up the name"
        if node.keywords or node.decorator_list or getattr(node, "type_params", None):
            return "has a class keyword, decorator, or type parameter"
        scope = self.bindings.module_of_file(member.file.path).existing_scope_of(node)
        hooks = scope.bound_names & _HOOKS_THAT_CHANGE_WHAT_A_CLASS_IS
        if hooks:
            return f"defines {min(hooks)}"
        if scope.explicitly_global:
            return "has a `global` statement, which can make a def in its body a function of the module"
        if len(
            self.bindings.binding_occurrences_of(member.symbol)
        ) != 1 or global_may_be_rebound(self.context, member.symbol):
            return "is bound more than once, or may be replaced by other code"
        return None

    def _is_known_base(self, file: SourceFile, base: ast.expr) -> bool:
        base = without_subscript(base)
        return (
            self._is_builtin(file, base, "object")
            or self.class_named_by(file, base) is not None
            or self._names_of_standard_base(file, base) is not None
        )

    def _names_of_standard_base(
        self, file: SourceFile, base: ast.expr
    ) -> frozenset[str] | None:
        origin = origin_of_expression(self.context, file, base)
        if origin is None or is_a_file_of_the_workspace_too(self.context, origin):
            return None
        return names_of_standard_base(
            self.context.workspace.target, standard_object(self.context, origin)
        )

    def standard_bases(
        self, family: Family
    ) -> list[tuple[ClassDefinition, StandardObject]]:
        """The classes from the standard library that classes of the family are based on, other than `object`."""
        if family not in self._standard_bases:
            self._standard_bases[family] = [
                (member, found)
                for member in self.members(family)
                for base in map(without_subscript, member.node.bases)
                if self._names_of_standard_base(member.file, base) is not None
                for origin in [origin_of_expression(self.context, member.file, base)]
                if origin is not None
                for found in [standard_object(self.context, origin)]
                if found is not None
            ]
        return self._standard_bases[family]

    def why_a_base_may_use(
        self, family: Family, names: set[str]
    ) -> tuple[str, Location] | None:
        """Why a base class from the standard library may have one of the names, or find a method by it."""
        target = self.context.workspace.target
        for member, base in self.standard_bases(family):
            name = next(
                (
                    n
                    for n in sorted(names)
                    if may_be_used_by_standard_base(target, base, n)
                ),
                None,
            )
            if name is not None:
                return (
                    f"{member.node.name} has the base class {base.name}, which may have {name} or look it up",
                    member.location,
                )
        for member, base in self.standard_bases(family):
            if is_test_case(target, base) and self._chooses_tests_by_another_prefix():
                return (
                    f"the workspace changes by which names unittest finds the methods of {member.node.name}",
                    member.location,
                )
            if is_test_case(target, base):
                where = where_test_gets_a_computed_name(self, family)
                if where is not None:
                    return (
                        f"{member.node.name} is a unittest.TestCase, which may get the name of a method here, computed",
                        where,
                    )
        if any(is_exception(target, base) for _, base in self.standard_bases(family)):
            return self._class_that_may_have_a_caught_class_as_its_base(names)
        return None

    def _chooses_tests_by_another_prefix(self) -> bool:
        return not WORDS_THAT_CHANGE_WHAT_UNITTEST_FINDS.isdisjoint(
            words_of_code(self.context.workspace)
        )

    def _may_be_any_class(self, file: SourceFile, base: ast.expr) -> bool:
        base = without_subscript(base)
        origin = origin_of_expression(self.context, file, base)
        return (
            origin is None
            or origin.kind not in (SymbolKind.BUILTIN, SymbolKind.EXTERNAL)
        ) and self.class_named_by(file, base) is None

    def _class_that_may_have_a_caught_class_as_its_base(
        self, names: set[str]
    ) -> tuple[str, Location] | None:
        """`sys.exc_info()` and `__exit__` give the class of an exception, which a class statement can use as a base."""
        for definitions in self.definitions.values():
            for definition in definitions:
                if any(
                    self.bindings_in_class(definition, name) for name in names
                ) and any(
                    self._may_be_any_class(definition.file, base)
                    for base in definition.node.bases
                ):
                    return (
                        f"{definition.node.name} has a base class that is not known, which may be the class of a "
                        "caught exception",
                        definition.location,
                    )
        return None

    def class_named_by(self, file: SourceFile, node: ast.expr) -> Symbol | None:
        origin = origin_of_expression(self.context, file, node)
        return origin if origin in self.definitions else None

    def _is_builtin(self, file: SourceFile, node: ast.expr, *names: str) -> bool:
        origin = origin_of_expression(self.context, file, node)
        return (
            origin is not None
            and origin.kind is SymbolKind.BUILTIN
            and origin.name in names
        )

    # ---- what an expression is ----

    def family_of_receiver(self, file: SourceFile, node: ast.expr) -> Family | None:
        """The family when the value is certainly a class of it, or an object of one of its classes."""
        class_symbol = (
            self._class_of_object(file, node)
            or self._class_received_as_first_parameter(file, node)
            or self.class_named_by(file, node)
        )
        return None if class_symbol is None else self.family_of(class_symbol)

    def is_certainly_an_object(self, file: SourceFile, node: ast.expr) -> bool:
        """Not a class: for what is of a family for certain, or by its type hints."""
        if self._is_a_class_or_super(file, node):
            return False
        if self._class_of_object(file, node) is not None:
            return True
        if self.type_hints is None:
            return False
        found = self.type_hints.type_of(file, node)
        return not isinstance(found, NotKnown) and not any(
            choice.is_the_class for choice in found.choices
        )

    def _is_a_class_or_super(self, file: SourceFile, node: ast.expr) -> bool:
        return (
            self.class_named_by(file, node) is not None
            or self._class_received_as_first_parameter(file, node) is not None
            or (
                isinstance(node, ast.Call)
                and self._is_builtin(file, node.func, "super")
            )
        )

    def _class_of_object(self, file: SourceFile, node: ast.expr) -> Symbol | None:
        """A class of the family of the object that the expression certainly gives."""
        if isinstance(node, ast.Call):
            if self._is_builtin(file, node.func, "super"):
                return self._class_whose_super_it_is(file, node)
            return self._class_constructed_by(file, node)
        if isinstance(node, ast.Name):
            found = method_whose_first_parameter_is(self.context, file, node)
            if found is not None:
                class_node, method = found
                if not self.receives_an_object(file, method):
                    return None
                return symbol_of_class(self.context, file, class_node)
        if isinstance(node, (ast.Name, ast.Attribute)):
            return self._class_of_variable(file, node)
        return None

    def _class_received_as_first_parameter(
        self, file: SourceFile, node: ast.expr
    ) -> Symbol | None:
        """The class for `cls` of a class method."""
        if not isinstance(node, ast.Name):
            return None
        found = method_whose_first_parameter_is(self.context, file, node)
        if found is None or not self.receives_a_class(file, found[1]):
            return None
        return symbol_of_class(self.context, file, found[0])

    def receives_an_object(
        self, file: SourceFile, method: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> bool:
        if method.name in METHODS_RECEIVING_THE_CLASS:
            return False
        made = what_decorators_make(self.context, file, method)
        return (
            made is not None
            and made
            not in (
                Made.STATIC_METHOD,
                Made.CLASS_METHOD,
            )
        ) or all(
            decorates_for_pytest(self.context, file, d) for d in method.decorator_list
        )

    def receives_a_class(
        self, file: SourceFile, method: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> bool:
        if method.name == "__new__":
            return not method.decorator_list
        return what_decorators_make(self.context, file, method) is Made.CLASS_METHOD

    def _class_constructed_by(self, file: SourceFile, call: ast.Call) -> Symbol | None:
        symbol = self.class_named_by(file, call.func)
        if symbol is None:
            return None
        makes_other_objects = any(
            self.bindings_in_class(member, "__new__")
            for member in self.members(self.family_of(symbol))
        )
        if makes_other_objects or self.may_create_a_class(call, symbol):
            return None
        return symbol

    def may_create_a_class(self, call: ast.Call, called: Symbol) -> bool:
        """`Color("Shade", "RED BLUE")` makes a class, where Color is an Enum without members."""
        gets_one_value = len(call.args) == 1 and not (
            call.keywords or isinstance(call.args[0], ast.Starred)
        )
        return not gets_one_value and any(
            is_enumeration(self.context.workspace.target, base)
            for _, base in self.standard_bases(self.family_of(called))
        )

    def class_of_super(self, file: SourceFile, call: ast.Call) -> Symbol | None:
        """The class whose methods `super()` or `super(C, self)` is written for."""
        if not self._is_builtin(file, call.func, "super"):
            return None
        return self._class_whose_super_it_is(file, call)

    def _class_whose_super_it_is(
        self, file: SourceFile, call: ast.Call
    ) -> Symbol | None:
        if call.args:
            return self.class_named_by(file, call.args[0])
        function = self._function_around(file, call)
        while function is not None:
            holder = self._definition_around(file, function)
            if isinstance(holder, ast.ClassDef):
                return symbol_of_class(self.context, file, holder)
            function = holder
        return None

    def _function_around(self, file: SourceFile, node: ast.AST) -> ast.AST | None:
        around = self._definition_around(file, node)
        return (
            around if isinstance(around, (*_FUNCTION_DEFINITIONS, ast.Lambda)) else None
        )

    def _definition_around(self, file: SourceFile, node: ast.AST) -> ast.AST | None:
        """The function, lambda, or class whose body holds the node; its decorators, defaults, and bases are outside."""
        inner, around = node, self.context.parents.of(file, node)
        while around is not None:
            if isinstance(around, (*_FUNCTION_DEFINITIONS, ast.ClassDef)):
                if inner in around.body:
                    return around
            elif isinstance(around, ast.Lambda) and inner is around.body:
                return around
            inner, around = around, self.context.parents.of(file, around)
        return None

    def _class_of_variable(self, file: SourceFile, node: ast.expr) -> Symbol | None:
        """The class when every statement that binds the variable assigns a new object of one family to it."""
        classes = [
            self._class_constructed_by(value_file, value)
            if isinstance(value, ast.Call)
            else None
            for value_file, value in self._values_of_variable(file, node)
        ]
        if not classes or None in classes:
            return None
        families = {self.family_of(class_symbol) for class_symbol in classes}
        return classes[0] if len(families) == 1 else None

    def is_builtin_value(
        self, file: SourceFile, node: ast.expr, other_than: Family
    ) -> bool:
        """Whether the value is certainly of a builtin type: a literal, `str(x)`, or a variable that only holds those; and
        not of the family, since `str(x)` can give an object of a subclass of `str`.
        """
        is_builtin = self._makes_builtin_value
        if self.standard_bases(other_than):
            is_builtin = _is_plain_literal
        return is_builtin(file, node) or (
            isinstance(node, (ast.Name, ast.Attribute))
            and bool(self._values_of_variable(file, node))
            and all(
                is_builtin(value_file, value)
                for value_file, value in self._values_of_variable(file, node)
            )
        )

    def _makes_builtin_value(self, file: SourceFile, node: ast.expr) -> bool:
        return isinstance(node, _LITERALS) or (
            isinstance(node, ast.Call)
            and self._is_builtin(file, node.func, *_BUILTINS_MAKING_BUILTIN_VALUES)
        )

    def _values_of_variable(
        self, file: SourceFile, node: ast.expr
    ) -> list[tuple[SourceFile, ast.expr]]:
        """What the statements that bind the variable of a function or a module assign to it; empty when anything else
        may set it.
        """
        occurrences = self.bindings.module_of_file(file.path).occurrences_of_node(node)
        if len(occurrences) != 1 or occurrences[0].alternatives:
            return []
        origin = origin_of_expression(self.context, file, node)
        if origin is None or origin.kind is not SymbolKind.BINDING:
            return []
        if origin.scope:
            if origin.scope[-1].kind is not ScopeKind.FUNCTION:
                return []
        elif global_may_be_rebound(
            self.context, origin
        ) or self.may_be_set_through_an_object(origin.name):
            return []
        values = []
        for binding in self.bindings.binding_occurrences_of(origin):
            binding_file = self.context.file(binding.file)
            statement = self.context.parents.of(binding_file, binding.node)
            if isinstance(statement, ast.Assign):
                if binding.node not in statement.targets:
                    return []
            elif not isinstance(statement, (ast.AnnAssign, newer_syntax.NamedExpr)):
                return []
            if statement.value is None:
                return []
            values.append((binding_file, statement.value))
        return values

    def may_be_set_through_an_object(self, name: str) -> bool:
        """`x.order = ...`, where x may be the module of the variable, however the code got it."""
        return any(
            o.symbol.kind is SymbolKind.ATTRIBUTE
            and o.symbol.name == name
            and o.role is not OccurrenceRole.ATTRIBUTE_READ
            and isinstance(o.node, ast.Attribute)
            and not self._is_first_parameter(self.context.file(o.file), o.node.value)
            for o in self.bindings.occurrences
        )

    def _is_first_parameter(self, file: SourceFile, node: ast.expr) -> bool:
        return (
            isinstance(node, ast.Name)
            and method_whose_first_parameter_is(self.context, file, node) is not None
        )

    # ---- what hands out a class ----

    def why_open(self, family: Family) -> list[tuple[str, Location]]:
        """Each place that may give code a class of the family as a value, or one of its functions without an object."""
        if family not in self._why_open:
            self._why_open[family] = list(self._find_why_open(family))
        return self._why_open[family]

    def _find_why_open(self, family: Family) -> Iterator[tuple[str, Location]]:
        look_for_unseen_subclasses(self.context, family)
        for symbol in sorted(family, key=lambda symbol: (symbol.module, symbol.name)):
            for occurrence in self.bindings.occurrences_with_origin(symbol):
                file = self.context.file(occurrence.file)
                if self.type_hints is not None and is_in_a_type_hint(
                    self.context, file, occurrence.node
                ):
                    continue
                is_attribute_of_a_class = (
                    occurrence.role is OccurrenceRole.IMPORT_BINDING
                    and occurrence.scope.kind is ScopeKind.CLASS
                )
                if (
                    occurrence.role in _ROLES_THAT_ONLY_NAME_A_CLASS
                    and not is_attribute_of_a_class
                ):
                    continue
                if occurrence.role in (
                    OccurrenceRole.READ,
                    OccurrenceRole.ATTRIBUTE_READ,
                ) and self._keeps_the_class_to_itself(
                    file, occurrence.expression_node, family
                ):
                    continue
                yield (
                    f"{symbol.name} is used other than by calling it (such as a value)",
                    file.location_of_offsets(
                        occurrence.start_offset, occurrence.end_offset
                    ),
                )
            why = why_a_class_may_have_unseen_subclasses(self.context, symbol)
            if why is not None:
                yield f"{symbol.name} {why}", self.definitions[symbol][0].location
        for member in self.members(family):
            yield from self._where_the_body_hands_out_a_method(member)
            yield from self._where_methods_hand_out_the_class(member, family)
            yield from self._where_the_body_may_give_a_library_the_class(member)
        yield from self._super_outside_the_family(family)
        yield from self._strings_that_name_a_class(family)
        yield from self._attributes_that_may_be_a_class(family)

    def _where_the_body_hands_out_a_method(
        self, member: ClassDefinition
    ) -> Iterator[tuple[str, Location]]:
        """`describers.append(describe)` in the class body gives a plain function, which can be called with any object."""
        scope = self.bindings.module_of_file(member.file.path).existing_scope_of(
            member.node
        )
        methods = {
            o.symbol.name
            for o in self.bindings.occurrences_in_file(member.file.path)
            if o.scope is scope
            and o.role is OccurrenceRole.DEFINITION
            and isinstance(o.node, _FUNCTION_DEFINITIONS)
        }
        for name in sorted(methods):
            for use in self.bindings_in_class(member, name):
                if use.role is not OccurrenceRole.READ or self._extends_a_property(
                    member.file, use.node
                ):
                    continue
                yield (
                    f"{member.node.name} uses its method {name} as a value in its body",
                    member.file.location_of_offsets(use.start_offset, use.end_offset),
                )

    def _extends_a_property(self, file: SourceFile, node: ast.AST) -> bool:
        """`@total.setter`"""
        attribute = self.context.parents.of(file, node)
        if not isinstance(attribute, ast.Attribute):
            return False
        function = self.context.parents.of(file, attribute)
        return (
            attribute.attr in ("getter", "setter", "deleter")
            and isinstance(function, _FUNCTION_DEFINITIONS)
            and attribute in function.decorator_list
        )

    def _where_methods_hand_out_the_class(
        self, member: ClassDefinition, family: Family
    ) -> Iterator[tuple[str, Location]]:
        file = member.file
        for node in ast.walk(member.node):
            is_open = False
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                found = method_whose_first_parameter_is(self.context, file, node)
                is_open = (
                    found is not None
                    and self.receives_a_class(file, found[1])
                    and not self._keeps_the_class_to_itself(file, node, family)
                )
            elif isinstance(node, _FUNCTION_DEFINITIONS):
                is_open = self._may_lose_track_of_the_class_it_receives(file, node)
            elif isinstance(node, ast.Call):
                is_open = self._is_open_super(file, node, family)
            if is_open:
                yield (
                    f"a method of {member.node.name} may give the class itself to other code",
                    file.location_of_node(node),
                )

    def _super_outside_the_family(
        self, family: Family
    ) -> Iterator[tuple[str, Location]]:
        """`super(C, x)` can be written anywhere."""
        inside = {id(n) for m in self.members(family) for n in ast.walk(m.node)}
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                if (
                    isinstance(node, ast.Call)
                    and id(node) not in inside
                    and self._class_of_super_is_in(file, node, family)
                    and self._is_open_super(file, node, family)
                ):
                    yield (
                        "super() may give a function of the class to other code here",
                        file.location_of_node(node),
                    )

    def _class_of_super_is_in(
        self, file: SourceFile, call: ast.Call, family: Family
    ) -> bool:
        return self.class_of_super(file, call) in family

    def _is_open_super(self, file: SourceFile, call: ast.Call, family: Family) -> bool:
        return (
            self._is_builtin(file, call.func, "super")
            and not self._is_super_of_an_object(file, call)
            and not self._keeps_the_class_to_itself(file, call, family)
        )

    def _strings_that_name_a_class(
        self, family: Family
    ) -> Iterator[tuple[str, Location]]:
        """Whoever evaluates a string annotation gets the class."""
        names = self._names_of_classes(family)
        if self.type_hints is None:
            found = string_annotation_naming(
                self.context, names
            ) or string_used_as_a_type_naming(
                self.context, names, also_as_attributes=True
            )
        else:
            found = string_used_as_a_type_naming(
                self.context,
                names,
                places_of_strings_in_type_hints(self.context),
                also_as_attributes=True,
            )
        if found is not None:
            text, name, where = found
            yield f"the string {text!r}, which is used as a type, names {name}", where

    def _names_of_classes(self, family: Family) -> set[str]:
        """Also those that imports give them."""
        return {
            occurrence.symbol.name
            for symbol in family
            for occurrence in self.bindings.occurrences_with_origin(symbol)
            if occurrence.role in _ROLES_THAT_ONLY_NAME_A_CLASS
        }

    def _attributes_that_may_be_a_class(
        self, family: Family
    ) -> Iterator[tuple[str, Location]]:
        """`x.Order`, where x may be the module of the class, however the code got it."""
        names = self._names_of_classes(family)
        for occurrence in self.bindings.occurrences:
            if (
                occurrence.symbol.kind is not SymbolKind.ATTRIBUTE
                or occurrence.symbol.name not in names
                or not isinstance(occurrence.node, ast.Attribute)
            ):
                continue
            file = self.context.file(occurrence.file)
            if not is_standard_module(self.context, file, occurrence.node.value):
                yield (
                    f".{occurrence.symbol.name} may be the class here",
                    file.location_of_offsets(
                        occurrence.start_offset, occurrence.end_offset
                    ),
                )
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                looked_up = attribute_names_in_call(self.context, node)
                looked_up.update(getattr(node, "kwd_attrs", ()))
                if looked_up & names:
                    yield (
                        "this looks up an attribute that may be the class",
                        file.location_of_node(node),
                    )

    def _where_the_body_may_give_a_library_the_class(
        self, member: ClassDefinition
    ) -> Iterator[tuple[str, Location]]:
        """A descriptor gets the class that holds it. Python's own classmethod does so visibly, and reflection.py finds
        the descriptors of the workspace, which leaves those of other packages.
        """
        if not imports_other_packages(self.context):
            return
        scope = self.bindings.module_of_file(member.file.path).existing_scope_of(
            member.node
        )
        statements = [
            self._statement_binding(member, binding)
            for name in sorted(scope.bound_names)
            for binding in self.bindings_in_class(member, name)
            if binding.role in BINDING_ROLES
        ]
        for statement in [*member.node.body, *statements]:
            if not self._holds_no_descriptor_of_a_library(member.file, statement):
                yield (
                    f"this attribute of {member.node.name} may be from another package, which gets the class through it",
                    member.file.location_of_node(statement),
                )

    def _statement_binding(
        self, member: ClassDefinition, binding: Occurrence
    ) -> ast.AST:
        """The statement of the class body when it is what binds the name, else what binds it, such as `(x := field())`."""
        if binding.node in member.node.body:
            return binding.node
        return self.context.parents.of(member.file, binding.node) or binding.node

    def _holds_no_descriptor_of_a_library(
        self, file: SourceFile, statement: ast.AST
    ) -> bool:
        if isinstance(statement, _FUNCTION_DEFINITIONS):
            return all(self._is_of_python(file, d) for d in statement.decorator_list)
        if isinstance(statement, (ast.Assign, ast.AnnAssign)):
            return statement.value is None or self._is_of_python(file, statement.value)
        return isinstance(statement, (ast.Expr, ast.Pass, ast.Assert))

    def _is_of_python(self, file: SourceFile, value: ast.expr) -> bool:
        """Whether every name in the expression is a builtin, of the standard library or pytest, or a function or class of
        the workspace that is not called; what a function of the workspace gives back may come from anywhere.
        """
        if isinstance(value, ast.Lambda):
            return True
        for node in ast.walk(value):
            if isinstance(node, ast.Attribute) or not isinstance(node, ast.Name):
                continue
            if isinstance(node.ctx, ast.Store):
                continue
            origin = origin_of_expression(self.context, file, node)
            if origin is None:
                return False
            if origin.kind is SymbolKind.EXTERNAL and (
                origin.module.partition(".")[0] == "pytest"
                or self.context.workspace.target.is_of_the_standard_library(
                    origin.module
                )
            ):
                continue
            if origin.kind is not SymbolKind.BUILTIN:
                return False
        return True

    def _may_lose_track_of_the_class_it_receives(
        self, file: SourceFile, method: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> bool:
        if what_decorators_make(self.context, file, method) is None and any(
            self._is_builtin(file, d, "classmethod") for d in method.decorator_list
        ):
            return True  # another decorator gets the class
        positional = [*method.args.posonlyargs, *method.args.args]
        if not self.receives_a_class(file, method) or not isinstance(
            self.context.parents.of(file, method), ast.ClassDef
        ):
            return False
        if not positional:
            return method.args.vararg is not None
        [parameter] = self.bindings.module_of_file(file.path).occurrences_of_node(
            positional[0]
        )
        [definition] = [
            o
            for o in self.bindings.module_of_file(file.path).occurrences_of_node(method)
            if o.role is OccurrenceRole.DEFINITION
        ]
        return len(self.bindings.occurrences_of(definition.symbol)) != 1 or any(
            use.role not in (OccurrenceRole.PARAMETER, OccurrenceRole.READ)
            for use in self.bindings.occurrences_of(parameter.symbol)
        )

    def _is_super_of_an_object(self, file: SourceFile, call: ast.Call) -> bool:
        """`super()` in a class method finds plain functions, which `super().show(other)` calls with any object."""
        if len(call.args) == 2:
            return self._class_of_object(file, call.args[1]) is not None
        method = self._function_around(file, call)
        return (
            not call.args
            and isinstance(method, _FUNCTION_DEFINITIONS)
            and isinstance(self.context.parents.of(file, method), ast.ClassDef)
            and self.receives_an_object(file, method)
        )

    def _keeps_the_class_to_itself(
        self, file: SourceFile, node: ast.expr, family: Family
    ) -> bool:
        """Whether this use of a class of the family, as `C`, `cls`, or `super()`, gives nobody the class or a function
        of it that can be called with an object of another type.
        """
        parent = self.context.parents.of(file, node)
        if isinstance(parent, ast.Attribute):
            return self._keeps_functions_to_objects(file, parent, family)
        if isinstance(parent, ast.Subscript) and parent.value is node:  # `Base[int]`
            node, parent = parent, self.context.parents.of(file, parent)
            return isinstance(parent, ast.ClassDef) and node in parent.bases
        if isinstance(parent, ast.ClassDef):
            return node in parent.bases
        if isinstance(parent, (ast.ExceptHandler, ast.Raise)):
            return True
        if isinstance(parent, ast.Compare):
            return all(isinstance(o, (ast.Is, ast.IsNot)) for o in parent.ops)
        if isinstance(parent, ast.Tuple):
            node, parent = parent, self.context.parents.of(file, parent)
            if isinstance(parent, ast.ExceptHandler):
                return True
            return isinstance(parent, ast.Call) and self._is_type_tested(
                file, parent, node
            )
        if not isinstance(parent, ast.Call):
            return False
        return (
            parent.func is node
            or self._is_type_tested(file, parent, node)
            or self._is_first_argument_of_super(file, parent, node)
            or self._is_the_class_of_a_new_object(file, parent, node)
        )

    def _is_type_tested(self, file: SourceFile, call: ast.Call, node: ast.AST) -> bool:
        return (
            self._is_builtin(file, call.func, "isinstance", "issubclass")
            and len(call.args) == 2
            and call.args[1] is node
        )

    def _is_first_argument_of_super(
        self, file: SourceFile, call: ast.Call, node: ast.AST
    ) -> bool:
        """`super(C, self)`; and `super(C, cls)`, whose own use is checked where the family is searched for super()."""
        return self._is_builtin(file, call.func, "super") and len(call.args) == 2

    def _is_the_class_of_a_new_object(
        self, file: SourceFile, call: ast.Call, node: ast.AST
    ) -> bool:
        """`super().__new__(cls)` and `object.__new__(C)`, but not `other.__new__(cls)`, which can keep it."""
        if (
            not isinstance(call.func, ast.Attribute)
            or call.func.attr != "__new__"
            or not call.args
            or call.args[0] is not node
        ):
            return False
        maker = call.func.value
        return self._is_builtin(file, maker, "object") or (
            isinstance(maker, ast.Call) and self._is_builtin(file, maker.func, "super")
        )

    def _keeps_functions_to_objects(
        self, file: SourceFile, attribute: ast.Attribute, family: Family
    ) -> bool:
        [occurrence] = self.bindings.module_of_file(file.path).occurrences_of_node(
            attribute
        )
        name = occurrence.symbol.name
        if not isinstance(attribute.ctx, ast.Load):
            return self._sets_a_plain_attribute(file, attribute, name, family)
        found = [
            (member, o)
            for member in self.members(family)
            for o in self.bindings_in_class(member, name)
        ]
        if not found:
            # Anything else is an attribute of `type`, such as `mro`, or raises an AttributeError that holds the class.
            return name in _ATTRIBUTES_THAT_ONLY_DESCRIBE_A_CLASS or (
                name == "__new__" and self._makes_an_object_of(file, attribute, family)
            )
        return all(
            self._is_called_with_an_object_of_the_family(
                file, attribute, member, o, family
            )
            for member, o in found
        )

    def _sets_a_plain_attribute(
        self, file: SourceFile, attribute: ast.Attribute, name: str, family: Family
    ) -> bool:
        statement = self.context.parents.of(file, attribute)
        if isinstance(statement, ast.Assign):
            is_assigned = attribute in statement.targets
        elif isinstance(statement, ast.AugAssign):
            is_assigned = any(
                self.bindings_in_class(m, name) for m in self.members(family)
            )
        else:
            return False
        return (
            not is_dunder_name(name)
            and is_assigned
            and (
                not imports_other_packages(self.context)
                or self._is_of_python(file, statement.value)
            )
        )

    def _makes_an_object_of(
        self, file: SourceFile, attribute: ast.Attribute, family: Family
    ) -> bool:
        """`C.__new__(C)`"""
        call = self.context.parents.of(file, attribute)
        if not (isinstance(call, ast.Call) and call.func is attribute and call.args):
            return False
        made = self._class_received_as_first_parameter(
            file, call.args[0]
        ) or self.class_named_by(file, call.args[0])
        return made in family

    def _is_called_with_an_object_of_the_family(
        self,
        file: SourceFile,
        attribute: ast.Attribute,
        member: ClassDefinition,
        binding: Occurrence,
        family: Family,
    ) -> bool:
        """Also for what needs no object: a static method, a class method, or a variable of the class."""
        method = binding.node
        if not isinstance(method, _FUNCTION_DEFINITIONS):
            return binding.role in (OccurrenceRole.WRITE, OccurrenceRole.READ)
        call = self.context.parents.of(file, attribute)
        first_argument = None
        if isinstance(call, ast.Call) and call.func is attribute and call.args:
            first_argument = call.args[0]
        if method.name == "__new__":
            return self._makes_an_object_of(file, attribute, family)
        made = what_decorators_make(self.context, member.file, method)
        if made in (Made.STATIC_METHOD, Made.CLASS_METHOD):
            return True
        return (
            made is Made.METHOD
            and first_argument is not None
            and self._class_of_object(file, first_argument) in family
        )

    # ---- type hints ----

    def places_where_type_hints_name(self, family: Family) -> list[Location]:
        """Each place that would open the family if type hints were not trusted."""
        places = [
            file.location_of_offsets(occurrence.start_offset, occurrence.end_offset)
            for symbol in family
            for occurrence in self.bindings.occurrences_with_origin(symbol)
            for file in [self.context.file(occurrence.file)]
            if is_in_a_type_hint(self.context, file, occurrence.node)
        ]
        found = string_annotation_naming(self.context, self._names_of_classes(family))
        if found is not None:
            places.append(found[2])
        return sorted(places, key=lambda p: (p.file, p.start.line, p.start.column))


def class_families(
    context: AnalyzedWorkspace, *, trusts_type_hints: bool = False
) -> ClassFamilies:
    key = ("class-families", trusts_type_hints)
    if key not in context.cache:
        context.cache[key] = ClassFamilies(context, trusts_type_hints=trusts_type_hints)
    return context.cache[key]
