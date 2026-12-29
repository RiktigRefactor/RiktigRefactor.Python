"""What a name, or a dotted path such as `package.module.function`, can mean.

This is the one place that follows a name to the module, function, or class that it was imported as. It collects everything
that can give the name its value: the imports and other statements that bind it, star imports, code elsewhere that assigns
`module.name`, and a submodule, which its first import binds in the package. A name certainly means something only when all
of these agree. Whoever needs to find every use must look at what the name can mean, and whoever needs a proof must ask for
what it certainly means.
"""

from __future__ import annotations

import ast
import builtins
import functools
import importlib
import types
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from riktigrefactor.dunder_all import DunderAllElsewhere
from riktigrefactor.import_roots import ImportRoots, is_key_without_a_module_name
from riktigrefactor.standard_library import (
    MODULES_THAT_DO_SOMETHING_WHEN_IMPORTED,
    STANDARD_LIBRARY_MODULES,
)
from riktigrefactor.uses_of_paths import SuspectPaths, Use, UsesOfPaths
from riktigrefactor.workspace import SourceFile, Workspace

if TYPE_CHECKING:
    from riktigrefactor.protocol import Location
    from riktigrefactor.semantics import Occurrence, OccurrenceRole, Symbol

_WORDS_OF_CODE_THAT_LOADS_MODULES_BY_NAME = (
    "import_module",
    "__import__",
    "runpy",
    "pkgutil",
    "importlib",
)


@dataclass(frozen=True)
class Meaning:
    possible: frozenset[Symbol]
    is_open: bool = False
    """Whether it can also be something that is not known."""

    @property
    def certain(self) -> Symbol | None:
        return (
            next(iter(self.possible))
            if len(self.possible) == 1 and not self.is_open
            else None
        )

    def __bool__(self) -> bool:
        return bool(self.possible) or self.is_open

    def __or__(self, other: Meaning) -> Meaning:
        return Meaning(self.possible | other.possible, self.is_open or other.is_open)


NOTHING = Meaning(frozenset())
UNKNOWN = Meaning(frozenset(), True)


@dataclass(frozen=True)
class ImportedName:
    """One `import module`, `import module as name` (`member` is None), or `from module import member`."""

    file: SourceFile
    start_offset: int
    module: str
    member: str | None
    is_whole_path: bool
    """False for `import a.b`, which binds `a`."""
    is_relative: bool = False


@dataclass(frozen=True)
class StarImport:
    start_offset: int
    end_offset: int
    module: str
    is_relative: bool = False


@dataclass
class NamesOfFile:
    file: SourceFile
    module_level_names: set[str]
    star_imports: list[StarImport]
    submodules: frozenset[str]
    """Of the package, when the file is its `__init__`."""


class NameMeanings:
    def __init__(
        self,
        workspace: Workspace,
        files: dict[str, NamesOfFile],
        known_module_names: set[str],
        imports_of_symbol: dict[Symbol, list[ImportedName]],
        occurrences_of_symbol: dict[Symbol, list[Occurrence]],
        occurrences_of_node: Callable[[str, ast.AST], list[Occurrence]],
        make_symbol: Callable[[str, str, str], Symbol],
        binding_roles: frozenset[OccurrenceRole],
        roots: ImportRoots,
    ) -> None:
        self.workspace = workspace
        self.roots = roots
        self.files = files
        self.known_module_names = known_module_names
        self.imports_of_symbol = imports_of_symbol
        self.occurrences_of_symbol = occurrences_of_symbol
        self.occurrences_of_node = occurrences_of_node
        self.make_symbol = make_symbol
        """From the kind, the module, and the name; for symbols that no scope holds."""
        self.binding_roles = binding_roles
        self.assigned_from_outside: set[Symbol] = set()
        """Module globals that code assigns or deletes as `module.name`; set after the other names are known."""
        self.modules_whose_objects_code_may_change: set[str] = set()
        """`*` means every module, because some code can get a module object, or its namespace, by its name."""
        self.names_that_code_sets_by_name: set[str] = set()
        self.names_given_to_calls: set[str] = set()
        self.modules_set_by_computed_names: set[str] = set()
        self._cache: dict[Symbol, Meaning] = {}
        self._uses_of_paths: UsesOfPaths | None = None
        self._dunder_all_elsewhere: DunderAllElsewhere | None = None
        self._is_finding_dunder_all = False
        self._loaded_cache: dict[str, dict[str, int]] = {}
        self._modules_loaded_anywhere = self._find_modules_loaded_anywhere()
        self._loads_modules_by_name = any(
            word in file.file.text
            for file in files.values()
            for word in _WORDS_OF_CODE_THAT_LOADS_MODULES_BY_NAME
        )

    def _find_modules_loaded_anywhere(self) -> set[str]:
        imported = {
            star.module for file in self.files.values() for star in file.star_imports
        }
        for file in self.workspace.files.values():
            for node in ast.walk(file.tree):
                if isinstance(node, ast.Import):
                    imported |= {alias.name for alias in node.names}
        for imports in self.imports_of_symbol.values():
            for one in imports:
                imported.add(
                    one.module if one.member is None else f"{one.module}.{one.member}"
                )
        return {
            ".".join(parts[:n])
            for parts in (name.split(".") for name in imported)
            for n in range(1, len(parts) + 1)
        }

    def _may_be_loaded(self, submodule: str) -> bool:
        return submodule in self._modules_loaded_anywhere or self._loads_modules_by_name

    def may_be_set_from_outside(self, symbol: Symbol) -> bool:
        if symbol in self.assigned_from_outside:
            return True
        if symbol.scope:
            return False
        if symbol.module in self.modules_set_by_computed_names:
            return True
        is_known_to_be_changeable = (
            symbol.module in self.modules_whose_objects_code_may_change
        )
        if is_known_to_be_changeable and symbol.name in self.names_given_to_calls:
            return True
        is_changeable = (
            is_known_to_be_changeable
            or "*" in self.modules_whose_objects_code_may_change
        )
        return is_changeable and symbol.name in self.names_that_code_sets_by_name

    def builtin_may_be_replaced(self, name: str) -> bool:
        """`builtins.print = show`, `setattr(builtins, "print", show)`, or `mock.patch("builtins.print", show)`."""
        return (
            name in self.names_that_code_sets_by_name
            or f"builtins.{name}" in self.names_given_to_calls
        )

    def forget(self) -> None:
        self._cache.clear()
        self._uses_of_paths = None
        self._dunder_all_elsewhere = None

    def uses_of(self, suspects: SuspectPaths) -> Iterator[Use]:
        """Every place in the workspace that is, or may be, one of the functions, classes, or objects, however the
        program names it: also through another module, or as an attribute of a module that is used as a value.

        A use without a call, such as `other = vars`, may do anything that the function does, so refuse it.
        An import that nothing reads is no use.
        """
        return iter(self._known_uses().of(suspects))

    def may_be_passed_on(self, module: str) -> bool:
        """Whether the module of the workspace, or a package that holds it, is used as a value, as in `show(lib)`, so
        that a function which code does not name there may get it.
        """
        return self._known_uses().may_be_passed_on(module)

    def _known_uses(self) -> UsesOfPaths:
        if self._uses_of_paths is None:
            self._uses_of_paths = UsesOfPaths(self)
        return self._uses_of_paths

    def names_in_module(self, module: str, other_names: Iterable[str]) -> set[str]:
        """The names that the module of the workspace has, and all the others when a star import may give it some."""
        prefix = f"{module}."
        names = {
            known[len(prefix) :].partition(".")[0]
            for known in self.known_module_names
            if known.startswith(prefix)
        }
        file = self._module_file(module)
        if file is not None:
            names |= file.module_level_names
            if file.star_imports:
                names.update(other_names)
        return names

    def why_dunder_all_may_be_set_elsewhere(
        self, module: str
    ) -> tuple[str, Location | None] | None:
        """Code that may set or change the `__all__` of the module, besides its own statements that name it."""
        if self._dunder_all_elsewhere is None:
            if self._is_finding_dunder_all:  # to follow a name, this asks itself
                return "it is not known yet", None
            self._is_finding_dunder_all = True
            self._dunder_all_elsewhere = DunderAllElsewhere(self)
            self._is_finding_dunder_all = False
            self._cache.clear()
        return self._dunder_all_elsewhere.why_it_may_be_set(module)

    # ---- symbols ----

    def of_symbol(self, symbol: Symbol) -> Meaning:
        known = self._cache.get(symbol)
        if known is None:
            known = self._of_symbol(symbol, frozenset())
            self._cache[symbol] = known
        return known

    def _of_symbol(self, symbol: Symbol, seen: frozenset[Symbol]) -> Meaning:
        if symbol in seen:
            return NOTHING
        if symbol in self._cache:
            return self._cache[symbol]
        itself = Meaning(frozenset({symbol}))
        file = self.files.get(symbol.module)
        if symbol.kind == "unresolved-name" and file is not None:
            found = (
                self._given_by_star_imports(file, symbol.name, seen | {symbol})
                or itself
            )
            return found | UNKNOWN if self.may_be_set_from_outside(symbol) else found
        if symbol.kind != "binding":
            return itself
        seen = seen | {symbol}
        imports = self.imports_of_symbol.get(symbol, [])
        bindings = [
            o
            for o in self.occurrences_of_symbol.get(symbol, [])
            if o.role in self.binding_roles
        ]
        found = NOTHING
        for imported in imports:
            found |= self._of_import(imported, seen)
        if len(bindings) != len(imports) or not bindings:
            found |= itself
        if self.may_be_set_from_outside(symbol):
            found |= UNKNOWN
        if symbol.scope or file is None:
            return found or itself
        if not self._is_bound_after_star_imports(file, symbol, bindings):
            found |= self._given_by_star_imports(file, symbol.name, seen)
        submodule = f"{file.file.module_key}.{symbol.name}"
        is_submodule = symbol.name in file.submodules and self._may_be_loaded(submodule)
        if is_submodule and not self._submodule_is_hidden(
            file, symbol, imports, bindings
        ):
            found |= self._module(submodule)
        return found or itself

    def _module(self, name: str) -> Meaning:
        kind = "module" if self._is_of_the_workspace(name) else "external"
        return Meaning(frozenset({self.make_symbol(kind, name, "")}))

    def _is_of_the_workspace(self, module: str) -> bool:
        return module in self.known_module_names or is_key_without_a_module_name(module)

    def _submodule(self, module: str, name: str) -> str | None:
        submodule = f"{module}.{name}"
        if submodule in self.known_module_names:
            return submodule
        return (
            self.roots.submodule(module, name)
            if is_key_without_a_module_name(module)
            else None
        )

    def _submodule_is_hidden(
        self,
        file: NamesOfFile,
        symbol: Symbol,
        imports: list[ImportedName],
        bindings: list[Occurrence],
    ) -> bool:
        """`from .utils import f as utils` loads the submodule, which binds it, and then binds the name for good."""
        submodule = f"{file.file.module_name}.{symbol.name}"
        return len(imports) == len(bindings) and all(
            imported.file is file.file
            and imported.module == submodule
            and imported.member is not None
            for imported in imports
        )

    # ---- imports and members of modules ----

    def _of_import(self, imported: ImportedName, seen: frozenset[Symbol]) -> Meaning:
        if imported.member is not None:
            found = NOTHING
            for module in self._modules_meant(
                imported.file, imported.module, imported.is_relative
            ):
                found |= self._of_member(
                    module, imported.member, imported.file, imported.start_offset, seen
                )
            return found
        first, *rest = (
            imported.module.split(".") if imported.is_whole_path else [imported.module]
        )
        found = NOTHING
        for module in self._modules_meant(imported.file, first, False):
            found |= self._module(module)
        for name in rest:  # `import a.b as c` reads the attribute `b` of `a`
            reached = NOTHING
            for symbol in found.possible:
                if symbol.kind == "external" or (
                    symbol.kind == "module" and not symbol.name
                ):
                    module = f"{symbol.module}.{symbol.name}".rstrip(".")
                    reached |= self._of_member(module, name, imported.file, None, seen)
                else:
                    reached |= UNKNOWN
            found = Meaning(reached.possible, reached.is_open or found.is_open)
        if found.certain is not None and found.certain.kind == "external":
            return self._module(imported.module)
        return found

    def _modules_meant(
        self, importer: SourceFile, module: str, is_relative: bool
    ) -> list[str]:
        """The module of the name, and each other one that the import can mean when it runs with another import root."""
        return [
            module,
            *sorted(self.roots.other_modules(importer, module, is_relative)),
        ]

    def member_symbol(self, module: str, name: str) -> Symbol:
        """The symbol that `module.name` reads, before it is followed."""
        file = self._module_file(module)
        if file is not None and name in file.module_level_names:
            return self.make_symbol("binding", file.file.module_key, name)
        submodule = self._submodule(module, name)
        if submodule is not None:
            return self.make_symbol("module", submodule, "")
        if self._is_of_the_workspace(module):
            return self.make_symbol(
                "unresolved-name",
                file.file.module_key if file is not None else module,
                name,
            )
        return self.member_outside_the_workspace(module, name)

    def member_outside_the_workspace(self, module: str, name: str) -> Symbol:
        """A builtin is the same symbol as its bare name, whatever leads to it.

        A name that the running Python has no builtin for stays a member of the module `builtins`, which nothing trusts:
        the program may add it, or another version may have it.
        """
        if module == "builtins" and _is_name_of_a_builtin(name):
            return self.make_symbol("builtin", "", name)
        return self.make_symbol("external", module, name)

    def of_member(
        self, module: str, name: str, reader: SourceFile, offset: int
    ) -> Meaning:
        return self._of_member(module, name, reader, offset, frozenset())

    def _module_file(self, module: str) -> NamesOfFile | None:
        file = self.workspace.modules.get(module)
        return self.files.get(module if file is None else file.module_key)

    def file_of_module(self, module: str) -> SourceFile | None:
        found = self._module_file(module)
        return None if found is None else found.file

    def of_expression(self, file: SourceFile, node: ast.AST) -> Meaning:
        """What a name or a dotted path is; anything else is unknown."""
        if isinstance(node, ast.Name):
            occurrences = self.occurrences_of_node(file.path, node)
            return self.of_name(occurrences[0]) if len(occurrences) == 1 else UNKNOWN
        if not isinstance(node, ast.Attribute):
            return UNKNOWN
        base = self.of_expression(file, node.value)
        found = UNKNOWN if base.is_open else NOTHING
        for symbol in base.possible:
            if symbol.kind == "module":
                found |= self.of_member(
                    symbol.module, node.attr, file, file.start_offset(node)
                )
            elif self.is_the_builtins_module(symbol) and _is_name_of_a_builtin(
                node.attr
            ):
                found |= Meaning(
                    frozenset(
                        {self.member_outside_the_workspace("builtins", node.attr)}
                    )
                )
            else:
                found |= UNKNOWN
        return found

    def is_the_builtins_module(self, symbol: Symbol) -> bool:
        """Also `__builtins__`, which is a dict instead in a module that is imported, but then it has no such attributes."""
        if symbol.kind == "external":
            return symbol.module == "builtins" and not symbol.name
        return (
            symbol.kind == "binding"
            and symbol.name == "__builtins__"
            and not symbol.scope
            and not any(
                o.role in self.binding_roles
                for o in self.occurrences_of_symbol.get(symbol, [])
            )
        )

    def members_read_by(
        self, file: SourceFile, node: ast.Attribute
    ) -> tuple[Symbol | None, tuple[Symbol, ...]]:
        """The member of a module that the attribute certainly is, or else each one that it can be."""
        base = self.of_expression(file, node.value)
        modules = sorted(
            symbol.module for symbol in base.possible if symbol.kind == "module"
        )
        members = tuple(self.member_symbol(module, node.attr) for module in modules)
        if base.certain is not None and members:
            return members[0], ()
        return None, members

    def _of_member(
        self,
        module: str,
        name: str,
        reader: SourceFile,
        offset: int | None,
        seen: frozenset[Symbol],
    ) -> Meaning:
        """What `module.name` can be; `offset` is where the reader uses it, or None right after it imported the submodule."""
        file = self._module_file(module)
        symbol = self.member_symbol(module, name)
        if file is None:
            return Meaning(frozenset({symbol}))
        submodule = self._submodule(module, name)
        if symbol.kind == "binding" and not (
            file.file is reader and submodule is not None
        ):
            return self._of_symbol(symbol, seen)
        if submodule is None:
            found = self._of_symbol(symbol, seen)
            return found | UNKNOWN if self._has_getattr(file, reader, offset) else found
        found = self._module(submodule) | self._given_by_star_imports(file, name, seen)
        if self.may_be_set_from_outside(
            self.make_symbol("unresolved-name", file.file.module_key, name)
        ):
            found |= UNKNOWN
        is_loaded = (
            offset is None
            or self._modules_loaded_by(reader).get(submodule, offset) < offset
        )
        if not is_loaded and self._has_getattr(file, reader, offset):
            found |= UNKNOWN  # `__getattr__` answers before the submodule is looked for
        return found

    def _has_getattr(
        self, file: NamesOfFile, reader: SourceFile, offset: int | None
    ) -> bool:
        if "__getattr__" not in file.module_level_names:
            return bool(self._given_by_star_imports(file, "__getattr__", frozenset()))
        if file.file is not reader or offset is None:
            return True
        return any(
            getattr(statement, "name", None) != "__getattr__"
            or file.file.start_offset(statement) < offset
            for statement in file.file.tree.body
            if any(
                getattr(n, "name", getattr(n, "id", None)) == "__getattr__"
                for n in ast.walk(statement)
            )
        )

    def _modules_loaded_by(self, file: SourceFile) -> dict[str, int]:
        """The modules that `import a.b` and `from a.b import c` at the top level of the file load, with the end of the first."""
        if file.path not in self._loaded_cache:
            loaded: dict[str, int] = {}
            for statement in file.tree.body:
                names: list[str] = []
                if isinstance(statement, ast.Import):
                    names = [alias.name for alias in statement.names]
                elif (
                    isinstance(statement, ast.ImportFrom)
                    and statement.level == 0
                    and statement.module
                ):
                    names = [statement.module]
                for name in names:
                    parts = name.split(".")
                    for length in range(1, len(parts) + 1):
                        loaded.setdefault(
                            ".".join(parts[:length]), file.end_offset(statement)
                        )
            self._loaded_cache[file.path] = loaded
        return self._loaded_cache[file.path]

    # ---- star imports ----

    def _given_by_star_imports(
        self, file: NamesOfFile, name: str, seen: frozenset[Symbol]
    ) -> Meaning:
        found = NOTHING
        for star in file.star_imports:
            for module in self._modules_meant(file.file, star.module, star.is_relative):
                found |= self._public_member(module, name, file.file, seen)
        return found

    def _public_member(
        self, module: str, name: str, reader: SourceFile, seen: frozenset[Symbol]
    ) -> Meaning:
        if not self._is_of_the_workspace(module):
            names = _public_names_of_standard_module(module)
            if names is None:
                return UNKNOWN
            return (
                Meaning(frozenset({self.member_outside_the_workspace(module, name)}))
                if name in names
                else NOTHING
            )
        file = self._module_file(module)
        symbol = self.member_symbol(module, name)
        if (
            file is not None
            and name.startswith("_")
            and "__all__" not in file.module_level_names
            and self.why_dunder_all_may_be_set_elsewhere(file.file.module_key) is None
        ):
            return NOTHING
        if symbol.kind == "unresolved-name":
            found = UNKNOWN if self.may_be_set_from_outside(symbol) else NOTHING
            if file is None or symbol in seen:
                return found
            return found | self._given_by_star_imports(file, name, seen | {symbol})
        if symbol.kind == "module" and not self._may_be_loaded(symbol.module):
            if file is None or "__all__" not in file.module_level_names:
                return NOTHING
        return self._of_member(module, name, reader, None, seen)

    def _is_bound_after_star_imports(
        self, file: NamesOfFile, symbol: Symbol, bindings: list[Occurrence]
    ) -> bool:
        """Every star import is a statement of the module before the one that binds the name, and nothing reads it in between."""
        if not file.star_imports:
            return True
        last_star = max(star.end_offset for star in file.star_imports)
        ends = [
            file.file.end_offset(statement)
            for statement in file.file.tree.body
            if isinstance(
                statement,
                (
                    ast.Import,
                    ast.ImportFrom,
                    ast.FunctionDef,
                    ast.AsyncFunctionDef,
                    ast.ClassDef,
                    ast.Assign,
                ),
            )
            for binding in bindings
            if binding.file == file.file.path
            and file.file.start_offset(statement)
            <= binding.start_offset
            < file.file.end_offset(statement)
            and not binding.scope.path
        ]
        ends = [end for end in ends if end > last_star]
        if not ends:
            return False
        first = min(ends)
        return not any(
            o.file == file.file.path
            and o.start_offset < first
            and o.role not in self.binding_roles
            for o in self.occurrences_of_symbol.get(symbol, [])
        )

    # ---- names in class bodies ----

    def of_name(self, occurrence: Occurrence) -> Meaning:
        """What the name is where it is read; a class body sees its own variables only after it has bound them."""
        symbols = [occurrence.symbol, *occurrence.alternatives]
        if occurrence.alternatives:
            symbols = list(self._symbols_read_in_class_body(occurrence))
        found = NOTHING
        for symbol in symbols:
            found |= self.of_symbol(symbol)
            if symbol.kind == "builtin" and occurrence.role == "import-source-name":
                continue  # it is looked up in the module `builtins`, and not in this one
            if (
                symbol.kind in ("builtin", "module")
                and occurrence.file in self.workspace.files
            ):
                module_key = self.workspace.files[occurrence.file].module_key
                found |= self._given_by_star_imports(
                    self.files[module_key],
                    occurrence.symbol.name or occurrence.source_name,
                    frozenset(),
                )
        return found

    def _symbols_read_in_class_body(self, occurrence: Occurrence) -> Iterable[Symbol]:
        class_node = occurrence.scope.node
        symbols = (occurrence.symbol, *occurrence.alternatives)
        if not isinstance(class_node, ast.ClassDef) or occurrence.scope.kind != "class":
            return symbols
        file = self.workspace.files[occurrence.file]
        spans = [(file.start_offset(s), file.end_offset(s), s) for s in class_node.body]
        bound = [
            o
            for o in self.occurrences_of_symbol.get(occurrence.symbol, [])
            if o.role != "read"
        ]
        if any(
            end <= occurrence.start_offset and _always_binds(s, occurrence.symbol.name)
            for _, end, s in spans
        ):
            if all(o.role in self.binding_roles for o in bound):
                return symbols[:1]
        first = min(
            (
                start
                for start, end, _ in spans
                for o in bound
                if start <= o.start_offset < end
            ),
            default=None,
        )
        if first is not None and occurrence.end_offset <= first:
            return symbols[1:]
        return symbols


def _always_binds(statement: ast.stmt, name: str) -> bool:
    if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return statement.name == name
    if isinstance(statement, (ast.Import, ast.ImportFrom)):
        return any(
            (alias.asname or alias.name.partition(".")[0]) == name
            for alias in statement.names
        )
    if isinstance(statement, ast.Assign):
        return any(
            isinstance(target, ast.Name) and target.id == name
            for target in statement.targets
        )
    return False


def _is_name_of_a_builtin(name: str) -> bool:
    """Not an attribute that the module has as every module does, such as `__name__`."""
    return name in vars(builtins) and name not in vars(types.ModuleType("any"))


@functools.lru_cache(maxsize=None)
def _public_names_of_standard_module(module: str) -> frozenset[str] | None:
    top = module.partition(".")[0]
    if (
        top not in STANDARD_LIBRARY_MODULES
        or top in MODULES_THAT_DO_SOMETHING_WHEN_IMPORTED
    ):
        return None
    try:
        found = importlib.import_module(module)
    except ImportError:
        return None
    return frozenset(
        getattr(
            found, "__all__", [name for name in vars(found) if not name.startswith("_")]
        )
    )
