"""Decides whether a string, or a call that gets names, can name a symbol: a module global, an attribute, or a parameter.

These are the ways in which the text of a program names something without the syntax of a name:
- a path to it, with any prefix and suffix: `"lib.describe"`, `"lib:describe"`, `"ext://lib.STREAM"`, f"{module}.describe";
- a field of a format string: `"{0.total}"`, `"{module.VERSION}"`;
- code in a string that a library runs: doctests, timeit, cProfile, `python -c`, also when it is bytes;
- a keyword of a call that also gets the module: `mock.patch.multiple(lib, describe=...)`,
  `mock.patch.multiple(__name__, describe=...)`, `mock.patch.dict("lib.__dict__", describe=...)`;
- a Python script without a suffix, which is not among the files that the tool changes.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    code_that_is_run_may_use,
    find_dynamic_access,
    spells_in_a_format_field,
)
from riktigrefactor.module_import_effects import names_the_file_may_be_imported_as
from riktigrefactor.name_locations import (
    IDENTIFIER,
    NAME_CHARACTERS,
    readings_of_text,
    words_in_text,
)
from riktigrefactor.protocol import DynamicAccess, Location, Position
from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.star_imports import globals_given_by_star_imports
from riktigrefactor.uses_of_paths import SuspectPaths, Use
from riktigrefactor.workspace import SourceFile

_PATH_IN_TEXT = re.compile(
    rf"(?<![{NAME_CHARACTERS}.]){IDENTIFIER}(?:[.:]{IDENTIFIER})+"
)
_PATH_AFTER_A_COMPUTED_MODULE = re.compile(
    rf"(?:%s|\{{[^{{}}]*\}})[.:]([{NAME_CHARACTERS}]+)"
)
_REST_OF_A_PATH = re.compile(rf"[.:]([{NAME_CHARACTERS}]+)(?:\.[{NAME_CHARACTERS}]+)*")
_LIBRARIES_RUNNING_STRINGS = {
    "bdb",
    "cProfile",
    "code",
    "pdb",
    "profile",
    "profiling",
    "timeit",
    "trace",
}
_FUNCTIONS_RUNNING_STRINGS = SuspectPaths(
    "builtins.compile",
    "builtins.eval",
    "builtins.exec",
    *(
        f"{module}.{function}"
        for module in (*_LIBRARIES_RUNNING_STRINGS, "profiling.tracing")
        for function in ("Timer", "repeat", "run", "runctx", "runeval", "timeit")
    ),
)
_METHODS_RUNNING_STRINGS = SuspectPaths("*.compile", "*.eval", "*.exec")
_METHODS_OF_LIBRARIES_RUNNING_STRINGS = SuspectPaths(
    *(
        f"*.{name}"
        for name in (
            "Timer", "push", "repeat", "run", "runcode", "runctx", "runeval", "runsource", "timeit",
        )
    ),
)  # fmt: skip

_FUNCTIONS_THAT_PATCH_A_MEMBER = SuspectPaths(
    "unittest.mock.patch.dict",
    "unittest.mock.patch.multiple",
    "unittest.mock.patch.object",
    "*.delattr",
    "*.dict",
    "*.multiple",
    "*.object",
    "*.setattr",
)


@dataclass(frozen=True)
class NameInText:
    """A text that can name one of the symbols."""

    description: str
    location: Location
    words: frozenset[str] = frozenset()
    """Every word of the text when it is code, which can pass a parameter by keyword; nothing for a path."""


def find_access_by_spelling(
    context: AnalyzedWorkspace,
    symbols: Iterable[Symbol],
    *,
    follows_star_imports: bool = False,
    also_when_only_seen: bool = False,
) -> Iterator[tuple[DynamicAccess, str, Location | None]]:
    """What find_dynamic_access yields, and each text that names one of the module globals, such as the path that
    `mock.patch("lib.describe")` gets.
    """
    symbols = list(symbols)
    yield from find_dynamic_access(
        context,
        symbols,
        follows_star_imports=follows_star_imports,
        also_when_only_seen=also_when_only_seen,
    )
    for found in find_strings_naming_globals(context, symbols):
        yield DynamicAccess.MATCHING_STRINGS, found.description, found.location


def global_may_be_rebound(context: AnalyzedWorkspace, symbol: Symbol) -> bool:
    """Whether code outside the module's own statements may rebind the module global, also by a path in a string, as
    `mock.patch("lib.describe")` does. Code in a string that only mentions the name, as a doctest does, does not count.
    """
    return symbol.is_module_global and (
        context.bindings.global_may_be_rebound_elsewhere(symbol)
        or code_that_is_run_may_use(context, symbol)
        or path_naming_global(context, symbol) is not None
        or symbol.module in _modules_patched_by_computed_names(context)
    )


def _modules_patched_by_computed_names(context: AnalyzedWorkspace) -> set[str]:
    """The modules that `mock.patch.multiple("lib", **{name: fake})`, `mock.patch.object(lib, name, fake)`, and the like
    change. A target that is a path put together at run time is a limitation, as is an unknown object.
    """
    key = "modules-patched-by-computed-names"
    if key not in context.cache:
        finder = _Finder(context, {}, None)
        context.cache[key] = {
            module
            for use in context.bindings.meanings.uses_of(_FUNCTIONS_THAT_PATCH_A_MEMBER)
            for module in _modules_that_it_patches(finder, use)
        }
    return context.cache[key]


def _modules_that_it_patches(finder: _Finder, use: Use) -> set[str]:
    if use.call is None:
        may_patch_anything = not (use.is_of_an_unknown_object or use.is_of_its_module)
        return set(finder.context.bindings.modules) if may_patch_anything else set()
    target = _argument(use.call, 0, {"in_dict", "target"})
    if target is None:
        return set()
    function = use.path.rpartition(".")[2]
    if function in ("dict", "multiple"):
        fakes = [k.value for k in use.call.keywords if k.arg is None]
        if function == "dict":
            fakes += filter(None, [_argument(use.call, 1, {"values"})])
        is_computed = not all(map(_spells_its_keys, fakes))
    else:
        name = _argument(use.call, 1, {"attribute", "name"})
        is_computed = name is not None and not any(
            isinstance(node, ast.Constant) for node in (name, target)
        )
    return finder.modules_given_as(use.file, target) if is_computed else set()


def _argument(call: ast.Call, index: int, names: set[str]) -> ast.expr | None:
    if index < len(call.args):
        return call.args[index]
    return next((k.value for k in call.keywords if k.arg in names), None)


def _spells_its_keys(values: ast.expr) -> bool:
    return isinstance(values, ast.Dict) and all(
        isinstance(key, ast.Constant) for key in values.keys
    )


def path_naming_global(context: AnalyzedWorkspace, symbol: Symbol) -> NameInText | None:
    """A text with a path to the module global, whether or not the module binds it."""
    key = ("path-naming-global", symbol)
    if key not in context.cache:
        finder = _Finder(context, {symbol.module: {symbol.name}}, None)
        context.cache[key] = next(finder.find_paths(), None)
    return context.cache[key]


def look_for_paths_naming_globals(
    context: AnalyzedWorkspace, symbols: Iterable[Symbol]
) -> None:
    """Answers `path_naming_global` for all of them at once, which is the usual case that no text names any."""
    unanswered = [
        symbol
        for symbol in symbols
        if symbol.is_module_global
        and ("path-naming-global", symbol) not in context.cache
    ]
    names_by_module: dict[str, set[str]] = {}
    for symbol in unanswered:
        names_by_module.setdefault(symbol.module, set()).add(symbol.name)
    if len(unanswered) > 1 and not any(
        _Finder(context, names_by_module, None).find_paths()
    ):
        context.cache.update(
            {("path-naming-global", symbol): None for symbol in unanswered}
        )


def find_strings_naming_globals(
    context: AnalyzedWorkspace,
    symbols: Iterable[Symbol],
    new_name: str | None = None,
    member: str | None = None,
) -> Iterator[NameInText]:
    """Yields each text that can name one of the module globals, or the `new_name` beside it, or that goes through it.

    With `member`, a path through the global to a member with another name is left out, and code that names the member counts.

    A path starts with any name that the module may be imported by, and can go through other modules that import it.
    A path that starts with a computed module name, such as f"{module}.describe", is taken to mean any module.
    """
    names_by_module: dict[str, set[str]] = {}
    for symbol in symbols:
        if symbol.is_module_global:
            names = names_by_module.setdefault(symbol.module, set())
            names.add(symbol.name)
            if new_name is not None:
                names.add(new_name)
            for given in globals_given_by_star_imports(context.bindings, symbol):
                names_by_module.setdefault(given.module, set()).update(names)
    if not names_by_module:
        return
    yield from _Finder(context, names_by_module, member).find()


def find_code_in_strings_naming(
    context: AnalyzedWorkspace, names: set[str]
) -> Iterator[NameInText]:
    """Code in strings, and scripts without a suffix, that have one of the names as a word."""
    for file in context.workspace.files.values():
        for node in _strings_run_as_code(context, file):
            words = words_in_text(_text_of(node))
            if not names.isdisjoint(words):
                yield NameInText(
                    f"the code in a string in {file.path}",
                    file.location_of_node(node),
                    words,
                )
    for path, text in context.workspace.scripts.items():
        words = words_in_text(text)
        if not names.isdisjoint(words):
            yield NameInText(
                f"the code in {path}, which is not a .py file,",
                Location(path, Position(1, 1), Position(1, 1)),
                words,
            )


def doctests_naming(
    context: AnalyzedWorkspace, names: set[str]
) -> Iterator[NameInText]:
    """Every doctest that has one of the names as a word, also where no file imports doctest, since
    `python -m doctest` and `pytest --doctest-modules` run them, out of sight of the analysis.
    """
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and ">>>" in node.value
                and not names.isdisjoint(words_in_text(node.value))
            ):
                yield NameInText(
                    f"the doctest in a string in {file.path}",
                    file.location_of_node(node),
                )


def texts_reaching_function(
    context: AnalyzedWorkspace,
    file: SourceFile,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
) -> Iterator[NameInText]:
    """Texts through which a library can get the function, or the class that calls it, and then call it."""
    holder = context.parents.of(file, function)
    if isinstance(holder, ast.ClassDef):
        definition, member = (
            holder,
            None if function.name.startswith("__") else function.name,
        )
    else:
        definition, member = function, None
    if (
        definition not in ast.walk(file.tree)
        or context.parents.of(file, definition) is None
    ):
        return
    origin = Symbol(SymbolKind.BINDING, file.module_key, (), definition.name)
    names = {
        o.symbol
        for o in context.bindings.occurrences_with_origin(origin)
        if o.symbol.is_module_global
    }
    yield from find_strings_naming_globals(context, names, member=member)


def _literal_strings(nodes: Iterable[ast.expr]) -> Iterator[ast.Constant]:
    return (
        node
        for node in nodes
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    )


def _strings_and_bytes(nodes: Iterable[ast.AST]) -> Iterator[ast.Constant]:
    return (
        node
        for node in nodes
        if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes))
    )


def _text_of(string: ast.Constant) -> str:
    """Bytes are decoded as Python decodes code: UTF-8, unless the code says otherwise."""
    if not isinstance(string.value, bytes):
        return str(string.value)
    try:
        return string.value.decode("utf-8")
    except UnicodeDecodeError:
        return string.value.decode("latin-1")


def _input_of_a_process(call: ast.Call) -> list[ast.expr]:
    """`subprocess.run([sys.executable], input=code)` and `process.communicate(code)`."""
    function = getattr(call.func, "attr", None)
    given = [keyword.value for keyword in call.keywords if keyword.arg == "input"]
    if function == "communicate":
        given += call.args[:1]
    return given


def _strings_run_as_code(
    context: AnalyzedWorkspace, file: SourceFile
) -> list[ast.Constant]:
    key = ("strings-run-as-code", file.path)
    if key not in context.cache:
        context.cache[key] = list(_find_strings_run_as_code(context, file))
    return context.cache[key]


def _find_strings_run_as_code(
    context: AnalyzedWorkspace, file: SourceFile
) -> Iterator[ast.Constant]:
    """Doctests in a workspace that imports doctest, what timeit, cProfile, exec, and the like get, `python -c "..."`, and
    what a process reads from its standard input, which can be a Python.
    """
    uses_doctest = _uses(context, {"doctest"})
    calls, any_string_may_be_code = _calls_running_strings(context)
    for node in ast.walk(file.tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, (str, bytes))
            and (
                (uses_doctest and ">>> " in _text_of(node))
                or (
                    any_string_may_be_code
                    and not isinstance(context.parents.of(file, node), ast.Expr)
                )
            )
        ):
            yield node
        elif isinstance(node, ast.Call):
            if id(node) in calls:
                given = [*node.args, *(keyword.value for keyword in node.keywords)]
            else:
                given = _input_of_a_process(node)
            for argument in given:
                yield from _strings_that_it_can_be(context, file, argument)
        elif isinstance(node, (ast.List, ast.Tuple)) and any(
            _text_of(e) == "-c" for e in _strings_and_bytes(node.elts)
        ):
            for element in node.elts:
                yield from _strings_that_it_can_be(context, file, element)


def _calls_running_strings(context: AnalyzedWorkspace) -> tuple[set[int], bool]:
    """The calls of a function that runs code in a string, and whether another use of one hides what it gets."""
    if "calls-running-strings" not in context.cache:
        uses_of = context.bindings.meanings.uses_of
        functions = list(uses_of(_FUNCTIONS_RUNNING_STRINGS))
        methods = list(uses_of(_METHODS_RUNNING_STRINGS))
        if _uses(context, _LIBRARIES_RUNNING_STRINGS):
            methods += uses_of(_METHODS_OF_LIBRARIES_RUNNING_STRINGS)
        context.cache["calls-running-strings"] = (
            {id(use.call) for use in (*functions, *methods)},
            any(use.call is None for use in functions),
        )
    return context.cache["calls-running-strings"]


def _strings_that_it_can_be(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr
) -> Iterator[ast.Constant]:
    yield from _strings_and_bytes(ast.walk(node))
    for occurrence in context.bindings.module_of_file(file.path).occurrences_of_node(
        node
    ):
        for binding in context.bindings.bindings_that_may_give(occurrence):
            parent = context.parents.of(context.file(binding.file), binding.node)
            if (
                binding.file == file.path
                and isinstance(parent, (ast.Assign, ast.AnnAssign))
                and parent.value is not None
            ):
                yield from _strings_and_bytes(ast.walk(parent.value))


def _uses(context: AnalyzedWorkspace, libraries: set[str]) -> bool:
    imported = context.cache.get("imported-libraries")
    if imported is None:
        imported = set()
        for file in context.workspace.files.values():
            for node in ast.walk(file.tree):
                if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    imported.add(node.module.partition(".")[0])
                elif isinstance(node, ast.Import):
                    imported |= {alias.name.partition(".")[0] for alias in node.names}
        context.cache["imported-libraries"] = imported
    return not libraries.isdisjoint(imported)


class _Finder:
    def __init__(
        self,
        context: AnalyzedWorkspace,
        names_by_module: dict[str, set[str]],
        member: str | None,
    ) -> None:
        self.context = context
        self.member = member
        self.names_by_module = names_by_module
        self.all_names = set().union(*names_by_module.values())
        self.modules_by_name: dict[str, set[str]] = {
            "__main__": set(context.bindings.modules)
        }
        for file in context.workspace.files.values():
            for name in names_the_file_may_be_imported_as(file):
                self.modules_by_name.setdefault(name, set()).add(file.module_key)

    def find(self) -> Iterator[NameInText]:
        yield from find_code_in_strings_naming(
            self.context, self.all_names | ({self.member} if self.member else set())
        )
        yield from self.find_paths()

    def find_paths(self) -> Iterator[NameInText]:
        """Texts with a path to one of the globals, and calls that get a module and the name of its member."""
        for path, text in self.context.workspace.scripts.items():
            if self._text_has_a_path_to_one(text):
                yield NameInText(
                    f"the code in {path}, which is not a .py file,",
                    Location(path, Position(1, 1), Position(1, 1)),
                )
        for file in self.context.workspace.files.values():
            run_as_code = {
                id(node) for node in _strings_run_as_code(self.context, file)
            }
            for node in ast.walk(file.tree):
                if (
                    isinstance(node, ast.Constant)
                    and isinstance(node.value, (str, bytes))
                    and self._string_names_one(node, file, id(node) in run_as_code)
                ):
                    yield NameInText(
                        f"the string {_shortened(node.value)!r} in {file.path}",
                        file.location_of_node(node),
                    )
                elif isinstance(node, ast.Call) and self._names_module_and_member(
                    file, node
                ):
                    description = f"a call with a module, or the name of one, and the name of its member in {file.path}"
                    yield NameInText(description, file.location_of_node(node))

    def _string_names_one(
        self, node: ast.Constant, file: SourceFile, is_run_as_code: bool
    ) -> bool:
        text = _text_of(node)
        if self.all_names.isdisjoint(
            words_in_text(text)
        ) and self._goes_through_no_module(text):
            return False
        if not is_run_as_code and isinstance(
            self.context.parents.of(file, node), ast.Expr
        ):
            return False  # a docstring, or a string that nothing uses
        if self._text_has_a_path_to_one(text):
            return True
        readings = readings_of_text(text)
        if any(
            name in self.all_names
            for reading in readings
            for name in _PATH_AFTER_A_COMPUTED_MODULE.findall(reading)
        ):
            return True
        rests = [_REST_OF_A_PATH.fullmatch(reading) for reading in readings]
        if not any(
            rest is not None and rest.group(1) in self.all_names for rest in rests
        ):
            return False
        joined = (
            ast.BinOp,
            *(
                getattr(ast, name)
                for name in ("JoinedStr", "TemplateStr")
                if hasattr(ast, name)
            ),
        )
        return isinstance(self.context.parents.of(file, node), joined)

    def _text_has_a_path_to_one(self, text: str) -> bool:
        return any(
            self._path_names_one(parts[start:])
            for reading in readings_of_text(text)
            for path in _PATH_IN_TEXT.findall(reading)
            for parts in (re.split("[.:]", path),)
            for start in range(len(parts) - 1)
        )

    def _goes_through_no_module(self, text: str) -> bool:
        return "." not in text and ":" not in text

    def _path_names_one(self, parts: list[str]) -> bool:
        return any(
            self._member_path_names_one(
                self.modules_by_name.get(".".join(parts[:length]), set()),
                parts[length:],
            )
            for length in range(1, len(parts))
        )

    def modules_given_as(self, file: SourceFile, target: ast.expr) -> set[str]:
        """What `lib`, `"lib"`, `"lib.__dict__"`, `import_module("lib")`, `__name__`, or `lib.__name__` can be."""
        if isinstance(target, ast.Name) and target.id == "__name__":
            return {file.module_key}
        if isinstance(target, ast.Attribute) and target.attr == "__name__":
            target = target.value
        meaning = self.context.bindings.meanings.of_expression(file, target)
        modules = {
            symbol.module
            for symbol in meaning.possible
            if symbol.kind is SymbolKind.MODULE
        }
        for string in _strings_that_it_can_be(self.context, file, target):
            modules |= self.modules_at(re.sub(r"\.__dict__$", "", _text_of(string)))
        return modules

    def modules_at(self, path: str) -> set[str]:
        """What `"package.module"`, or `"package.module.name"` where that name is a module, is."""
        found = set(self.modules_by_name.get(path, set()))
        holder, _, name = path.rpartition(".")
        if holder:
            for module in self.modules_at(holder):
                found |= self._modules_that_it_is(module, name)
        return found

    def _modules_that_it_is(self, module: str, name: str) -> set[str]:
        origins = self.context.bindings.possible_origins_of(
            Symbol(SymbolKind.BINDING, module, (), name)
        )
        return {origin.module for origin in origins if origin.kind is SymbolKind.MODULE}

    def _member_path_names_one(self, modules: set[str], members: list[str]) -> bool:
        for module in modules:
            if members[0] in self.names_by_module.get(module, set()):
                return (
                    self.member is None
                    or len(members) == 1
                    or members[1] == self.member
                )
            modules_below = self._modules_that_it_is(module, members[0])
            if (
                len(members) > 1
                and modules_below
                and self._member_path_names_one(modules_below, members[1:])
            ):
                return True
        return False

    def _names_module_and_member(self, file: SourceFile, call: ast.Call) -> bool:
        """`mock.patch.multiple("lib", describe=...)`, `mock.patch.multiple(lib, describe=...)`, and the like."""
        keywords = {keyword.arg for keyword in call.keywords if keyword.arg is not None}
        strings = {argument.value for argument in _literal_strings(call.args)}
        if self._names_member_of_a_namespace(file, call, keywords):
            return True
        if (keywords | strings).isdisjoint(self.all_names):
            return False
        if any(
            (keywords | strings) & self.names_by_module.get(module, set())
            for string in strings
            for module in self.modules_by_name.get(string, set())
        ):
            return True
        module_of_file = self.context.bindings.module_of_file(file.path)
        unknown_keywords = {
            keyword.arg
            for keyword in call.keywords
            for occurrence in module_of_file.occurrences_of_node(keyword)
            if occurrence.symbol.kind is SymbolKind.KEYWORD_OF_UNKNOWN_CALLEE
        }
        if unknown_keywords.isdisjoint(self.all_names):
            return False
        modules = {
            meaning.module
            for argument in call.args
            for meaning in self.context.bindings.meanings.of_expression(
                file, argument
            ).possible
            if meaning.kind is SymbolKind.MODULE
        }
        return any(
            unknown_keywords & self.names_by_module.get(module, set())
            for module in modules
        )

    def _names_member_of_a_namespace(
        self, file: SourceFile, call: ast.Call, keywords: set[str]
    ) -> bool:
        """`patch.multiple(__name__, describe=...)`, `patch.multiple(target="lib", describe=...)`, and
        `patch.dict("lib.__dict__", describe=...)` or `patch.dict("lib.__dict__", {"describe": ...})`.
        """
        given = [*call.args, *(keyword.value for keyword in call.keywords)]
        inside = [node for argument in given for node in ast.walk(argument)]
        strings = {node.value for node in _literal_strings(inside)}
        names = (keywords | strings) & self.all_names
        if not names:
            return False
        modules: set[str] = set()
        function = getattr(call.func, "attr", getattr(call.func, "id", None))
        if function == "multiple":
            for string in strings:
                modules |= self.modules_by_name.get(string, set())
        if any(string.endswith("__dict__") for string in strings):
            for string in strings:
                path, _, last = string.rpartition(".")
                if last == "__dict__":
                    modules |= self.modules_by_name.get(path, set())
        reads_own_name = any(
            isinstance(node, ast.Name) and node.id == "__name__" for node in inside
        )
        if reads_own_name and (
            function == "multiple"
            or any(string.endswith("__dict__") for string in strings)
        ):
            modules.add(file.module_key)
        return any(
            names & self.names_by_module.get(module, set()) for module in modules
        )


def _shortened(text: str | bytes) -> str | bytes:
    if len(text) <= 60:
        return text
    if isinstance(text, bytes):
        return text[:57] + b"..."
    return f"{text[:57]}..."


def spells_an_attribute(text: str, names: set[str]) -> bool:
    """`"total"`, `"order.total"` for attrgetter, and `"{0.total}"`."""
    return not names.isdisjoint(text.split(".")) or spells_in_a_format_field(
        text, names
    )
