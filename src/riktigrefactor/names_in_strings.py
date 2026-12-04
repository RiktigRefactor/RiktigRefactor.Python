"""Finds strings that a library resolves to a module global: `mock.patch("lib.describe")`, `pkgutil.resolve_name("lib:describe")`."""

import ast
import re
from collections.abc import Iterable, Iterator

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.module_import_effects import names_the_file_may_be_imported_as
from riktigrefactor.protocol import Location
from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.workspace import SourceFile

_WORD = re.compile(r"[^\W\d]\w*")
_DOTTED_PATH = re.compile(r"(\w+(?:\.\w+)*)(?::(\w+(?:\.\w+)*))?")
_PATH_AFTER_A_COMPUTED_MODULE = re.compile(r"(?:%s|\{[^{}]*\})[.:](\w+)")
_REST_OF_A_PATH = re.compile(r"[.:](\w+)(?:\.\w+)*")


def find_strings_naming_globals(
    context: AnalyzedWorkspace, symbols: Iterable[Symbol], new_name: str | None = None, member: str | None = None
) -> Iterator[tuple[str, Location]]:
    """Yields each string that is a path to one of the module globals, or to the `new_name` beside it, or through it.

    With `member`, a path through the global to a member with another name is left out.

    The path starts with any name that the module may be imported by, and can go through other modules that import it.
    A path that starts with a computed module name, such as f"{module}.describe", is taken to mean any module.
    """
    names_by_module: dict[str, set[str]] = {}
    for symbol in symbols:
        if symbol.is_module_global:
            names = names_by_module.setdefault(symbol.module, set())
            names.add(symbol.name)
            if new_name is not None:
                names.add(new_name)
    if not names_by_module:
        return
    yield from _Finder(context, names_by_module, member).find()


def _literal_strings(nodes: Iterable[ast.expr]) -> Iterator[ast.Constant]:
    return (node for node in nodes if isinstance(node, ast.Constant) and isinstance(node.value, str))


class _Finder:
    def __init__(self, context: AnalyzedWorkspace, names_by_module: dict[str, set[str]], member: str | None) -> None:
        self.context = context
        self.member = member
        self.names_by_module = names_by_module
        self.all_names = set().union(*names_by_module.values())
        self.modules_by_name: dict[str, set[str]] = {"__main__": set(context.bindings.modules)}
        for file in context.workspace.files.values():
            for name in names_the_file_may_be_imported_as(file):
                self.modules_by_name.setdefault(name, set()).add(file.module_key)

    def find(self) -> Iterator[tuple[str, Location]]:
        for file in self.context.workspace.files.values():
            for node in self._strings_run_as_code(file):
                if self.all_names & set(_WORD.findall(node.value)):
                    yield f"the code in a string in {file.path}", file.location_of_node(node)
            for node in ast.walk(file.tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and self._string_names_one(node, file):
                    yield f"the string {node.value!r} in {file.path}", file.location_of_node(node)
                elif isinstance(node, ast.Call) and self._names_module_and_member(node):
                    yield f"a call with the name of a module and of its member in {file.path}", file.location_of_node(node)

    def _strings_run_as_code(self, file: SourceFile) -> Iterator[ast.Constant]:
        """Doctests in a workspace that imports doctest, the arguments of timeit, and `[sys.executable, "-c", "..."]`."""
        uses_timeit = self._uses("timeit")
        for node in ast.walk(file.tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and ">>> " in node.value and self._uses("doctest"):
                yield node
            elif isinstance(node, ast.Call) and uses_timeit:
                callee = ast.unparse(node.func)
                if "timeit" in callee or "repeat" in callee or "Timer" in callee:
                    yield from _literal_strings([*node.args, *(keyword.value for keyword in node.keywords)])
            elif isinstance(node, (ast.List, ast.Tuple)) and any(isinstance(e, ast.Constant) and e.value == "-c" for e in node.elts):
                yield from _literal_strings(node.elts)

    def _uses(self, module_name: str) -> bool:
        return any(
            isinstance(node, ast.ImportFrom)
            and node.module == module_name
            or isinstance(node, ast.Import)
            and any(alias.name == module_name for alias in node.names)
            for file in self.context.workspace.files.values()
            for node in ast.walk(file.tree)
        )

    def _string_names_one(self, node: ast.Constant, file: SourceFile) -> bool:
        text = node.value
        path = _DOTTED_PATH.fullmatch(text)
        if path is not None:
            return self._path_names_one(path.group(1).split("."), path.group(2))
        if any(name in self.all_names for name in _PATH_AFTER_A_COMPUTED_MODULE.findall(text)):
            return True
        rest = _REST_OF_A_PATH.fullmatch(text)
        if rest is None or rest.group(1) not in self.all_names:
            return False
        joined = (ast.BinOp, *(getattr(ast, name) for name in ("JoinedStr", "TemplateStr") if hasattr(ast, name)))
        return isinstance(self.context.parents.of(file, node), joined)

    def _path_names_one(self, parts: list[str], after_colon: str | None) -> bool:
        if after_colon is not None:
            return self._member_path_names_one(self.modules_by_name.get(".".join(parts), set()), after_colon.split("."))
        return any(
            self._member_path_names_one(self.modules_by_name.get(".".join(parts[:length]), set()), parts[length:])
            for length in range(1, len(parts))
        )

    def _member_path_names_one(self, modules: set[str], members: list[str]) -> bool:
        for module in modules:
            if members[0] in self.names_by_module.get(module, set()):
                return self.member is None or len(members) == 1 or members[1] == self.member
            origins = self.context.bindings.possible_origins_of(Symbol(SymbolKind.BINDING, module, (), members[0]))
            modules_below = {origin.module for origin in origins if origin.kind is SymbolKind.MODULE}
            if len(members) > 1 and modules_below and self._member_path_names_one(modules_below, members[1:]):
                return True
        return False

    def _names_module_and_member(self, call: ast.Call) -> bool:
        """`mock.patch.multiple("lib", describe=...)` and the like."""
        strings = {argument.value for argument in call.args if isinstance(argument, ast.Constant) and isinstance(argument.value, str)}
        members = strings | {keyword.arg for keyword in call.keywords if keyword.arg is not None}
        return any(
            members & self.names_by_module.get(module, set())
            for string in strings
            for module in self.modules_by_name.get(string, set())
        )
