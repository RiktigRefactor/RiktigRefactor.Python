"""Which imports can be left out without anyone noticing: modules whose first import does nothing observable."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Union

from riktigrefactor.implicit_submodules import submodule_that_the_program_may_miss
from riktigrefactor.semantics import is_dunder_name, mangled_name
from riktigrefactor.source_files import names_the_path_may_be_imported_as, parts_of
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.standard_object import MODULE
from riktigrefactor.target_python import Target
from riktigrefactor.workspace import SourceFile, Workspace

ImportStatement = Union[ast.Import, ast.ImportFrom]

STANDARD_MODULES_WITHOUT_IMPORT_EFFECTS = frozenset(
    [
        "abc",
        "argparse",
        "ast",
        "bisect",
        "collections",
        "collections.abc",
        "contextlib",
        "copy",
        "dataclasses",
        "datetime",
        "decimal",
        "enum",
        "fractions",
        "functools",
        "heapq",
        "importlib",
        "importlib.resources",
        "io",
        "itertools",
        "json",
        "keyword",
        "math",
        "operator",
        "os",
        "os.path",
        "pathlib",
        "random",
        "re",
        "shutil",
        "statistics",
        "string",
        "subprocess",
        "symtable",
        "sys",
        "textwrap",
        "time",
        "tokenize",
        "types",
        "typing",
        "warnings",
    ]
)
PLATFORM_DEPENDENT_MODULES = frozenset(
    {"os", "os.path", "sys", "time", "subprocess", "shutil", "signal"}
)


_NAMES_THAT_MAKE_IMPORTS_LAZY = {
    "__lazy_modules__",
    "set_lazy_imports",
    "set_lazy_imports_filter",
}
_FUNCTIONS_READING_AN_ATTRIBUTE_BY_NAME = {
    "attrgetter",
    "delattr",
    "getattr",
    "hasattr",
    "setattr",
}


def module_imported_from(file: SourceFile, statement: ast.ImportFrom) -> str:
    if statement.level == 0:
        return statement.module or ""
    base = file.containing_package_name
    for _ in range(statement.level - 1):
        base = base.rpartition(".")[0]
    return ".".join(part for part in (base, statement.module) if part)


def is_standard_module_without_effects(workspace: Workspace, module: str) -> bool:
    return (
        is_listed_standard_module(workspace, module)
        and submodule_that_the_program_may_miss(workspace, module) is None
    )


def why_standard_module_may_have_effects(workspace: Workspace, module: str) -> str:
    """For a module that is_standard_module_without_effects does not accept."""
    if is_listed_standard_module(workspace, module):
        missed = submodule_that_the_program_may_miss(workspace, module)
        return f"importing {module} can load {missed}, which code reads without importing it"
    return f"{module} is not a module that is known to be importable without effects"


def is_listed_standard_module(workspace: Workspace, module: str) -> bool:
    top = module.partition(".")[0]
    is_shadowed = any(parts_of(path)[-1:] == (top,) for path in workspace.files)
    return (
        module in STANDARD_MODULES_WITHOUT_IMPORT_EFFECTS
        and top in STANDARD_LIBRARY_MODULES
        and not is_shadowed
    )


def from_import_calls_getattr_of(module_file: SourceFile) -> bool:
    """`from m import f` looks for `__path__` in `m`, which calls its `__getattr__` unless `m` is a package."""
    if module_file.is_package_initializer:
        return False
    pending: list[ast.AST] = [module_file.tree]
    while pending:
        node = pending.pop()
        name = getattr(node, "asname", None) or getattr(
            node, "id", getattr(node, "name", None)
        )
        if name == "__getattr__":
            return True
        if not isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
        ):
            pending.extend(ast.iter_child_nodes(node))
    return False


def is_always_defined_by(module_file: SourceFile, name: str) -> bool:
    """True when a statement directly in the module binds the name, and nothing deletes it."""
    if any(
        isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Del)
        for node in ast.walk(module_file.tree)
    ):
        return False
    for statement in module_file.tree.body:
        if (
            isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and statement.name == name
        ):
            return True
        if isinstance(statement, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name
            for target in statement.targets
        ):
            return True
        if isinstance(statement, (ast.Import, ast.ImportFrom)) and any(
            (alias.asname or alias.name) == name for alias in statement.names
        ):
            return True
    return False


def standard_member_import_problem(
    target: Target, module: str, name: str
) -> str | None:
    """Why `from module import name` of a standard module without import effects might fail or load a submodule."""
    if module in PLATFORM_DEPENDENT_MODULES:
        return f"whether {module} has {name} can depend on the platform"
    kind = target.kind_of_member(module, name)
    if kind is None:
        return f"{module} may not define {name}, so the import may raise ImportError"
    if kind == MODULE:
        return f"{name} is a module that may run only because of this import"
    return None


def why_first_import_may_have_effects(
    workspace: Workspace, module_name: str, importing_file: SourceFile
) -> str | None:
    """Why running a workspace module, and the packages that hold it, for the first time might do something observable.

    None when each of their statements only defines functions and classes, binds constants, or imports modules that
    are themselves free of import effects, none of which can raise.
    Loading the module also adds it to `sys.modules` and sets it as an attribute of its package; the caller checks
    that nothing relies on those.
    """
    return _FirstImportAnalysis(workspace, importing_file).why_module_and_packages(
        module_name
    )


def why_import_may_have_effects(
    workspace: Workspace, importing_file: SourceFile, statement: ImportStatement
) -> str | None:
    """Why running the import statement in the file might do something observable, if it is the first import of its
    modules; None when they are standard modules without import effects, or workspace modules that
    why_first_import_may_have_effects accepts. The caller checks that nothing reads `sys.modules`.
    """
    analysis = _FirstImportAnalysis(workspace, importing_file)
    if isinstance(statement, ast.Import):
        return analysis._why_import(importing_file, statement, _ModuleNames())
    return analysis._why_import_from(importing_file, statement, _ModuleNames())


_INERT_BUILTIN_TYPES = frozenset(
    {
        "bool",
        "bytes",
        "complex",
        "dict",
        "float",
        "frozenset",
        "int",
        "list",
        "object",
        "set",
        "str",
        "tuple",
        "type",
    }
)
_BUILTIN_GENERIC_TYPES = frozenset(
    {"dict", "frozenset", "list", "set", "tuple", "type"}
)


class _ModuleNames:
    """The names that the statements of a module, run so far, have bound."""

    def __init__(self) -> None:
        self.bound: set[str] = set()
        self.plain_classes: dict[str, type] = {}
        """Classes defined by a statement that the analysis accepted: their metaclass is `type`. Each has an empty
        class with the same bases and slots, to see whether Python can create a subclass."""
        self.type_checking_names: set[str] = set()
        """Names bound to `typing.TYPE_CHECKING`, or to the `typing` module (as `typing`)."""

    def bind(self, name: str) -> None:
        self.bound.add(name)
        self.plain_classes.pop(name, None)
        self.type_checking_names.discard(name)


class _FirstImportAnalysis:
    def __init__(self, workspace: Workspace, importing_file: SourceFile) -> None:
        self.workspace = workspace
        self.importing_file = importing_file
        self.finished: dict[str, str | None] = {}
        self.in_progress: set[str] = set()

    def why_module_and_packages(self, module_name: str) -> str | None:
        parts = module_name.split(".")
        for count in range(1, len(parts) + 1):
            name = ".".join(parts[:count])
            if name in self.workspace.modules:
                reason = self.why_module(name)
                if reason is not None:
                    return reason
            elif count == len(parts):
                return f"{name} is not a module of the workspace"
        return None

    def why_module(self, name: str) -> str | None:
        if name in self.finished:
            return self.finished[name]
        file = self.workspace.modules[name]
        if name in self.in_progress or file.path == self.importing_file.path:
            return f"{name} imports itself through other modules, so a name it imports may not be defined yet"
        candidates = [
            other.path
            for other in self.workspace.files.values()
            if name in names_the_file_may_be_imported_as(other)
        ]
        if len(candidates) > 1:
            return f"{name} may be any of {', '.join(candidates)}, depending on the import roots"
        self.in_progress.add(name)
        reason = self._why_statements(file, file.tree.body, _ModuleNames())
        self.in_progress.discard(name)
        self.finished[name] = reason
        return reason

    def _why_statements(
        self, file: SourceFile, statements: list[ast.stmt], names: _ModuleNames
    ) -> str | None:
        has_lazy_annotations = any(
            isinstance(statement, ast.ImportFrom)
            and statement.module == "__future__"
            and any(alias.name == "annotations" for alias in statement.names)
            for statement in file.tree.body
        )
        for statement in statements:
            bound_before = set(names.bound)
            reason = self._why_statement(file, statement, names, has_lazy_annotations)
            for name in sorted(names.bound - bound_before):
                if is_dunder_name(name) and name not in _DUNDER_NAMES_OF_A_PLAIN_MODULE:
                    reason = reason or f"Python may read {name} of the module"
            if reason is not None:
                return f"{reason} ({file.path}:{statement.lineno})"
        return None

    def _why_statement(
        self,
        file: SourceFile,
        statement: ast.stmt,
        names: _ModuleNames,
        has_lazy_annotations: bool,
    ) -> str | None:
        if isinstance(statement, ast.Pass) or _is_string_statement(statement):
            return None
        if isinstance(statement, ast.Import):
            return self._why_import(file, statement, names)
        if isinstance(statement, ast.ImportFrom):
            return self._why_import_from(file, statement, names)
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            reason = _why_function_definition(statement, names, has_lazy_annotations)
            names.bind(statement.name)
            return reason
        if isinstance(statement, ast.ClassDef):
            created = _class_that_the_statement_creates(
                statement, names, has_lazy_annotations
            )
            names.bind(statement.name)
            if isinstance(created, str):
                return created
            if not _defines(statement, "__init_subclass__"):
                names.plain_classes[statement.name] = created
            return None
        if isinstance(statement, (ast.Assign, ast.AnnAssign)):
            reason = _why_assignment(statement, names, has_lazy_annotations)
            for target in _assignment_targets(statement):
                names.bind(target)
            return reason
        if isinstance(statement, ast.If) and _is_type_checking(statement.test, names):
            if type_checking_may_be_set(self.workspace):
                return "typing.TYPE_CHECKING may be set to true"
            return self._why_statements(file, statement.orelse, names)
        return "this statement may do something"

    def _why_import(
        self, file: SourceFile, statement: ast.Import, names: _ModuleNames
    ) -> str | None:
        for alias in statement.names:
            if "." in alias.name:
                return f"importing {alias.name} sets a submodule as an attribute, which other code may rely on"
            if not is_standard_module_without_effects(self.workspace, alias.name):
                if alias.name not in self.workspace.modules:
                    return why_standard_module_may_have_effects(
                        self.workspace, alias.name
                    )
                reason = self.why_module_and_packages(alias.name)
                if reason is not None:
                    return reason
            bound = alias.asname or alias.name
            names.bind(bound)
            if alias.name == "typing" and bound == "typing":
                names.type_checking_names.add("typing")
        return None

    def _why_import_from(
        self, file: SourceFile, statement: ast.ImportFrom, names: _ModuleNames
    ) -> str | None:
        module = module_imported_from(file, statement)
        if module == "__future__":
            return None
        for alias in statement.names:
            if alias.name == "*":
                return f"`from {module} import *` may bind names that cannot be known"
        if "." in module and _attribute_is_read_anywhere(
            self.workspace, module.rpartition(".")[2]
        ):
            return f"importing {module} sets it as an attribute of its package, which other code may rely on"
        if is_standard_module_without_effects(self.workspace, module):
            for alias in statement.names:
                reason = standard_member_import_problem(
                    self.workspace.target, module, alias.name
                )
                if reason is not None:
                    return reason
        elif module in self.workspace.modules:
            reason = self.why_module_and_packages(module)
            if reason is not None:
                return reason
            if from_import_calls_getattr_of(self.workspace.modules[module]):
                return f"{module} defines __getattr__, which a from-import calls"
            for alias in statement.names:
                if f"{module}.{alias.name}" in self.workspace.modules:
                    return f"{alias.name} is a submodule of {module}, which the import may run"
                if not is_always_defined_by(self.workspace.modules[module], alias.name):
                    return f"{module} may not define {alias.name}, so the import may raise ImportError"
        else:
            return why_standard_module_may_have_effects(self.workspace, module)
        for alias in statement.names:
            bound = alias.asname or alias.name
            names.bind(bound)
            if module == "typing" and alias.name == "TYPE_CHECKING":
                names.type_checking_names.add(bound)
        return None


def _is_string_statement(statement: ast.stmt) -> bool:
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )


def _defines(class_definition: ast.ClassDef, name: str) -> bool:
    return any(
        isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef))
        and statement.name == name
        for statement in class_definition.body
    )


def _why_function_definition(
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    names: _ModuleNames,
    has_lazy_annotations: bool,
) -> str | None:
    if function.decorator_list:
        return f"the decorator of {function.name} runs code"
    arguments = function.args
    defaults = [
        *arguments.defaults,
        *(default for default in arguments.kw_defaults if default is not None),
    ]
    if not all(_is_inert_value(default, names) for default in defaults):
        return f"a default of {function.name} may run code"
    annotations = [
        argument.annotation
        for argument in [
            *arguments.posonlyargs,
            *arguments.args,
            *arguments.kwonlyargs,
            arguments.vararg,
            arguments.kwarg,
        ]
        if argument is not None and argument.annotation is not None
    ]
    if function.returns is not None:
        annotations.append(function.returns)
    if not has_lazy_annotations and not all(
        _is_inert_annotation(annotation, names) for annotation in annotations
    ):
        return f"an annotation of {function.name} may run code or raise"
    return None


_DUNDER_NAMES_OF_A_PLAIN_MODULE = {
    "__all__",
    "__author__",
    "__authors__",
    "__build__",
    "__contact__",
    "__copyright__",
    "__credits__",
    "__date__",
    "__description__",
    "__dir__",
    "__doc__",
    "__email__",
    "__getattr__",
    "__license__",
    "__maintainer__",
    "__status__",
    "__summary__",
    "__title__",
    "__uri__",
    "__url__",
    "__version__",
    "__version_info__",
}
_DUNDER_NAMES_A_CLASS_MAY_ASSIGN = {
    "__doc__",
    "__hash__",
    "__match_args__",
    "__module__",
    "__slots__",
}
"""Creating the class, or a subclass, does not call or check what the body assigns to them, but for the slots."""
_DUNDER_NAMES_A_CLASS_MAY_NOT_DEFINE = {
    "__annotate__",
    "__annotate_func__",
    "__annotations__",
    "__classcell__",
    "__classdict__",
    "__classdictcell__",
    "__conditional_annotations__",
    "__firstlineno__",
    "__qualname__",
    "__slots__",
    "__static_attributes__",
}


def _class_that_the_statement_creates(
    class_definition: ast.ClassDef, names: _ModuleNames, has_lazy_annotations: bool
) -> type | str:
    """An empty class with the same bases, slots, and names, or why creating the class may run code or raise."""
    reason = _why_class_definition(class_definition, names, has_lazy_annotations)
    if reason is not None:
        return reason
    bases = tuple(
        names.plain_classes.get(base.id, object)
        for base in class_definition.bases
        if isinstance(base, ast.Name)
    )
    namespace: dict[str, object] = {}
    if class_definition.body and _is_string_statement(class_definition.body[0]):
        namespace["__doc__"] = ""
    for statement in class_definition.body:
        bound = (
            _assignment_targets(statement)
            if isinstance(statement, (ast.Assign, ast.AnnAssign))
            else [getattr(statement, "name", None)]
        )
        for name in bound:
            if name == "__slots__":
                slots = _slots(getattr(statement, "value", None))
                if slots is None or name in namespace:
                    return f"the slots of {class_definition.name} are not a list of plain names"
                namespace[name] = slots
            elif name is not None:
                namespace[mangled_name(name, class_definition.name)] = None
    try:
        return type(class_definition.name, bases, namespace)
    except (TypeError, ValueError) as error:
        return f"Python may not be able to create {class_definition.name}: {error}"


def _slots(value: ast.expr | None) -> tuple[str, ...] | None:
    given = value.elts if isinstance(value, (ast.Tuple, ast.List)) else [value]
    slots = [
        element.value
        for element in given
        if isinstance(element, ast.Constant) and isinstance(element.value, str)
    ]
    is_plain = (
        len(slots) == len(given) == len(set(slots))
        and all(slot.isidentifier() for slot in slots)
        and not any(
            is_dunder_name(slot) and slot not in ("__dict__", "__weakref__")
            for slot in slots
        )
    )
    return tuple(slots) if is_plain else None


def _why_class_definition(
    class_definition: ast.ClassDef, names: _ModuleNames, has_lazy_annotations: bool
) -> str | None:
    if (
        class_definition.decorator_list
        or class_definition.keywords
        or getattr(class_definition, "type_params", None)
    ):
        return f"the decorator, keyword, or type parameter of {class_definition.name} may run code"
    for base in class_definition.bases:
        is_object = (
            isinstance(base, ast.Name)
            and base.id == "object"
            and "object" not in names.bound
        )
        if not (
            is_object or (isinstance(base, ast.Name) and base.id in names.plain_classes)
        ):
            return (
                f"a base of {class_definition.name} may run code when it is subclassed"
            )
    class_names = _ModuleNames()
    class_names.bound = set(names.bound)
    class_names.plain_classes = dict(names.plain_classes)
    for statement in class_definition.body:
        if isinstance(statement, ast.Pass) or _is_string_statement(statement):
            continue
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            reason = _why_function_definition(
                statement, class_names, has_lazy_annotations
            )
            class_names.bind(statement.name)
            if statement.name in _DUNDER_NAMES_A_CLASS_MAY_NOT_DEFINE:
                reason = f"Python reads {statement.name} when it creates {class_definition.name}"
        elif isinstance(statement, (ast.Assign, ast.AnnAssign)):
            reason = _why_assignment(statement, class_names, has_lazy_annotations)
            for target in _assignment_targets(statement):
                class_names.bind(target)
                if (
                    is_dunder_name(target)
                    and target not in _DUNDER_NAMES_A_CLASS_MAY_ASSIGN
                ):
                    reason = f"Python may call or check {target} when it creates {class_definition.name} or a subclass"
        else:
            reason = (
                f"a statement in the body of {class_definition.name} may do something"
            )
        if reason is not None:
            return reason
    return None


def _assignment_targets(statement: ast.Assign | ast.AnnAssign) -> list[str]:
    if isinstance(statement, ast.AnnAssign):
        targets: list[ast.expr] = (
            [statement.target] if statement.value is not None else []
        )
    else:
        targets = statement.targets
    return [target.id for target in targets if isinstance(target, ast.Name)]


def _why_assignment(
    statement: ast.Assign | ast.AnnAssign,
    names: _ModuleNames,
    has_lazy_annotations: bool,
) -> str | None:
    targets = (
        [statement.target]
        if isinstance(statement, ast.AnnAssign)
        else statement.targets
    )
    if not all(isinstance(target, ast.Name) for target in targets):
        return "an assignment to something other than a name may run code"
    if statement.value is not None and not _is_inert_value(statement.value, names):
        return "an assigned value may run code"
    if isinstance(statement, ast.AnnAssign) and not has_lazy_annotations:
        if not _is_inert_annotation(statement.annotation, names):
            return "an annotation may run code or raise"
    return None


def _is_inert_value(node: ast.expr, names: _ModuleNames) -> bool:
    """Evaluating the expression cannot run code or raise: literals, and names bound before it."""
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        return isinstance(node.operand, ast.Constant) and type(node.operand.value) in (
            int,
            float,
            complex,
        )
    if isinstance(node, (ast.Tuple, ast.List)):
        return all(
            not isinstance(element, ast.Starred) and _is_inert_value(element, names)
            for element in node.elts
        )
    if isinstance(node, ast.Set):
        return all(isinstance(element, ast.Constant) for element in node.elts)
    if isinstance(node, ast.Dict):
        return all(isinstance(key, ast.Constant) for key in node.keys) and all(
            _is_inert_value(value, names) for value in node.values
        )
    if isinstance(node, ast.Name):
        return node.id in names.bound or node.id in _INERT_BUILTIN_TYPES
    return False


def _is_inert_annotation(node: ast.expr, names: _ModuleNames) -> bool:
    """Evaluating the annotation cannot run code or raise: also `list[int]` and `int | None` of builtin or plain classes."""
    if _is_inert_value(node, names):
        return True
    if isinstance(node, ast.Subscript):
        is_builtin_generic = (
            isinstance(node.value, ast.Name)
            and node.value.id in _BUILTIN_GENERIC_TYPES
            and node.value.id not in names.bound
        )
        arguments = (
            node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        )
        return is_builtin_generic and all(
            _is_inert_annotation(argument, names) for argument in arguments
        )
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _is_union_operand(node.left, names) and _is_union_operand(
            node.right, names
        )
    return False


def _is_union_operand(node: ast.expr, names: _ModuleNames) -> bool:
    if isinstance(node, ast.Constant):
        return node.value is None
    if isinstance(node, ast.Name):
        is_builtin_type = node.id in _INERT_BUILTIN_TYPES and node.id not in names.bound
        return is_builtin_type or node.id in names.plain_classes
    if isinstance(node, (ast.Subscript, ast.BinOp)):
        return _is_inert_annotation(node, names)
    return False


def _is_type_checking(test: ast.expr, names: _ModuleNames) -> bool:
    if isinstance(test, ast.Name):
        return test.id in names.type_checking_names and test.id != "typing"
    return (
        isinstance(test, ast.Attribute)
        and test.attr == "TYPE_CHECKING"
        and isinstance(test.value, ast.Name)
        and test.value.id == "typing"
        and "typing" in names.type_checking_names
    )


_PATH_TO_TYPE_CHECKING = re.compile(r"(?:[\w:]*\.)*TYPE_CHECKING")


def type_checking_may_be_set(workspace: Workspace) -> bool:
    return any(True for _ in places_that_may_set_type_checking(workspace))


def places_that_may_set_type_checking(
    workspace: Workspace,
) -> Iterator[tuple[SourceFile, ast.AST]]:
    """What in the workspace may assign `typing.TYPE_CHECKING`, as `typing.TYPE_CHECKING = True`, setattr,
    `mock.patch("typing.TYPE_CHECKING", True)`, or `mock.patch.multiple("typing", TYPE_CHECKING=True)` do.
    """
    for file in workspace.files.values():
        for node in ast.walk(file.tree):
            is_set_as_attribute = (
                isinstance(node, ast.Attribute)
                and node.attr == "TYPE_CHECKING"
                and not isinstance(node.ctx, ast.Load)
            )
            is_spelled_in_a_string = (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and _PATH_TO_TYPE_CHECKING.fullmatch(node.value) is not None
            )
            if is_set_as_attribute or is_spelled_in_a_string:
                yield file, node
            elif isinstance(node, ast.keyword) and node.arg == "TYPE_CHECKING":
                yield file, node.value  # a keyword has no position before Python 3.9


def _attribute_is_read_anywhere(workspace: Workspace, name: str) -> bool:
    return any(
        may_read_attribute(node, name)
        for file in workspace.files.values()
        for node in ast.walk(file.tree)
    )


def may_read_attribute(node: ast.AST, name: str) -> bool:
    """`x.name`, and `hasattr(x, "name")` and the like, also with a name that is computed for what may be a module."""
    if isinstance(node, ast.Attribute):
        return node.attr == name
    if not isinstance(node, ast.Call):
        return False
    function = getattr(node.func, "id", getattr(node.func, "attr", None))
    if function not in _FUNCTIONS_READING_AN_ATTRIBUTE_BY_NAME:
        return False
    return any(
        isinstance(argument, ast.Constant) and argument.value == name
        for argument in node.args
    )


def imports_that_may_reach_by_another_module_name(
    workspace: Workspace, file: SourceFile, name: str
) -> Iterator[tuple[SourceFile, ImportStatement]]:
    """Each import statement that may reach the file's global `name` through a module name the workspace model does not
    resolve to the file (see names_the_file_may_be_imported_as): importing the name or `*` from it, or importing the
    module itself, or a package that may hold it, when some file reads an attribute spelled `name`.
    """
    other_names = names_the_file_may_be_imported_as(file) - {file.module_name}
    other_packages = {
        module.partition(".")[0] for module in other_names if "." in module
    } - set(workspace.modules)
    attribute_is_read = _attribute_is_read_anywhere(workspace, name)
    for other in workspace.files.values():
        for node in ast.walk(other.tree):
            if isinstance(node, ast.Import):
                if attribute_is_read and any(
                    alias.name in other_names
                    or alias.name.partition(".")[0] in other_packages
                    for alias in node.names
                ):
                    yield other, node
            elif isinstance(node, ast.ImportFrom):
                module = module_imported_from(other, node)
                if (
                    module in other_names
                    and any(alias.name in (name, "*") for alias in node.names)
                ) or (
                    attribute_is_read
                    and any(
                        f"{module}.{alias.name}" in other_names for alias in node.names
                    )
                ):
                    yield other, node


class SubmoduleNames:
    """The names that importing a submodule may bind in a module: all of them when `may_be_any`."""

    def __init__(self, names: set[str], may_be_any: bool) -> None:
        self.names = frozenset(names)
        self.may_be_any = may_be_any

    def __contains__(self, name: object) -> bool:
        return self.may_be_any or name in self.names


def names_of_submodules(workspace: Workspace, file: SourceFile) -> SubmoduleNames:
    """The names that importing a submodule binds in the file's module: the entries of its package's directory, and what
    the workspace imports from below it, which can be an extension module or a file that `__path__` leads to.

    Any entry `name` or `name.<suffix>` of the directory can be imported as `pkg.name`: a directory of data files or
    of only `__pycache__` is a namespace package, and a `.pyc` without source or an extension module is a module.
    Code that changes `__path__`, or sets it to make a plain module a package, can add any directory, so where the
    workspace mentions `__path__`, or the same list in `__spec__`, at all, every name may be one of a submodule.
    """
    names = set()
    if file.is_package_initializer:
        package = parts_of(file.path)
        for path in workspace.files:
            parts = parts_of(path)
            if len(parts) > len(package) and parts[: len(package)] == package:
                names.add(parts[len(package)])
        names |= _names_of_entries(workspace.root.joinpath(*package))
    prefixes = [f"{name}." for name in names_the_file_may_be_imported_as(file)]
    for other in workspace.files.values():
        for node in ast.walk(other.tree):
            if isinstance(node, ast.Import):
                imported = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                imported = [module_imported_from(other, node)]
            else:
                continue
            for module in imported:
                names |= {
                    module[len(prefix) :].partition(".")[0]
                    for prefix in prefixes
                    if module.startswith(prefix)
                }
    return SubmoduleNames(names, workspace_mentions_the_path_of_a_package(workspace))


def _names_of_entries(directory: Path) -> set[str]:
    """What each entry of the directory can be imported as, if anything: the part of its name before the first dot."""
    if not directory.is_dir():
        return set()
    return {entry.name.partition(".")[0] for entry in directory.iterdir()}


_NAMES_OF_THE_PATH_OF_A_PACKAGE = ("__path__", "submodule_search_locations")
"""The second, of the package's `__spec__`, is the same list."""


def workspace_mentions_the_path_of_a_package(workspace: Workspace) -> bool:
    cached = workspace.analysis_cache.get("mentions __path__")
    if cached is None:
        texts = [file.text for file in workspace.files.values()]
        cached = any(
            name in text
            for text in texts + list(workspace.scripts.values())
            for name in _NAMES_OF_THE_PATH_OF_A_PACKAGE
        )
        workspace.analysis_cache["mentions __path__"] = cached
    return cached


def workspace_makes_imports_lazy(workspace: Workspace) -> SourceFile | None:
    """A file that names `__lazy_modules__` or `sys.set_lazy_imports`, which make imports without `lazy` run at the first
    use of their names.
    """
    for file in workspace.files.values():
        for node in ast.walk(file.tree):
            values = [
                value for _, value in ast.iter_fields(node) if isinstance(value, str)
            ]
            if not _NAMES_THAT_MAKE_IMPORTS_LAZY.isdisjoint(values):
                return file
    return None


def names_the_file_may_be_imported_as(file: SourceFile) -> set[str]:
    """Its module name, and each shorter name it has when a directory above it is an import root, as pytest makes
    the directory of a test file: tests/helpers.py may be imported as `helpers` as well as `tests.helpers`; and the
    names of its paths through links to directories.
    """
    names = names_the_path_may_be_imported_as(file.path)
    for path in file.paths_through_links:
        names |= names_the_path_may_be_imported_as(path)
    return names
