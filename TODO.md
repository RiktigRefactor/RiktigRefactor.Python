# To do

## Target Python

Run only on the last 4 minor versions (3.12 to 3.15 now), to use newer Python.
For an older target, the engine runs on the newest of these that is installed, with a small probe on the target's Python.

1. Move the rest of what depends on the target's version behind `Target` in [target_python.py](src/riktigrefactor/target_python.py):
   - `STANDARD_LIBRARY_MODULES` in `standard_library.py`.
     `source_files.py` and `enclosing_project.py` read it before there is a `Workspace`, so they need the target first.
     Decide what a module that only the target, or only the running Python, has means there.
   - Keywords, for checking a new name: the `keyword` entries of `NOT_MOVED_YET` in [test_only_the_target_knows_its_version.py](tests/test_only_the_target_knows_its_version.py).
     Most check in a function that does not get the workspace.
   - The tables in `names_looked_up.py` and `implicit_submodules.py`.
   - Which code parses: `syntax_trees.parse` also gets pieces of code, such as types in strings, which a newer Python may accept and the target not.
   - `simplify_constant_condition.py` evaluates literal conditions with the running Python, with warnings as errors; decide whether that needs the target.
1. Let `Workspace.load` take the target.
1. Write the probe, which shares the code of `Target`'s in-process answers, and passes on `RecursionError`.
   - The process must live as long as the `Target`: descriptions of classes that no name leads to (such as C base classes) work only in it.
   - `is_subclass` passes on the `TypeError` of `issubclass` (some protocols), annotations hold constants that JSON lacks (such as `bytes`), and `has_module` is about what is installed for the target.
   - Measure the time per question, and batch them if slow.
1. Compare verdicts with and without the probe, on one version, for all cases and the corpus.
1. Raise the minimum, and delete `npm/older_python*.py` and the syntax tree repairs for older versions.

## Behavior changes

- Recognize functions under any name with `uses_of` in `name_meanings.py`: route the checks in the baseline of [test_no_new_spelling_checks.py](tests/test_no_new_spelling_checks.py).
  - Add Type Annotation still finds `get_type_hints`, `get_annotations`, `getfullargspec`, `create_autospec` and `singledispatch` by spelling.
  - A function only passed on or bound to an object is missed: `map(other, [0])` after `other = sys._getframe` (Inline Function), `log = logging.getLogger("a").warning` (Introduce Parameter), and `map(setattr, ...)`, `partial(setattr, item)` and `object.__setattr__` in a variable (Extract Variable, Remove Unused Returned Value).
  - Where a check allows something because of what a function is, add `certainly_is(file, node, AllowedPaths)` to replace `dotted_path_of` and `origin_of_expression`.
  - `names_set_by_spelling.py` and `semantics.py` find code that sets globals by spelling first, and by `uses_of` only for other names; `uses_of` alone would read every workspace twice.
- Bug: still accepted:
  - Remove Unused Import of `from pkg.sub import X` where `vars(pkg)`, `dir(pkg)`, `pkg.__dict__.get("sub")`, or `"sub" in globals()` in the package's `__init__.py` needs it.
  - Inline Function where `setattr` or a patch replaces the function through a variable, parameter, or loop variable holding its module.
  - Move to Module of a function that reads `tb_frame.f_code.co_filename`.
- Bug: [decide about a file that the program runs with `exec`](https://github.com/RiktigRefactor/RiktigRefactor.Python/issues/109), which Extract Method and Rename can break.
- Later: [decide whether Extract Method refuses in code that `__del__` runs](https://github.com/RiktigRefactor/RiktigRefactor.Python/issues/105).
- Bug: still accepted from the passes of 2026-12-30 (in the corpus with a `limitation:` line naming this file):
  - Extract IIFE: `type(super())()` in the selection, with `super` through an object; `uses_of` does not follow a function through `type(x)`.
  - Extract Method: `isinstance(o, P)` with a non-runtime-checkable protocol, in a function whose `__module__` is set to `abc` or `functools`, which `typing` exempts.
  - Move Static Member:
    - A class or function defined in the moved body records the module, and pickle finds it by a set `__qualname__`; Move to Module refuses every such body.
    - A method returns a class to a library, as a loader's `create_module` does, `namedtuple._make` and `types.new_class`, or a method of a Python base class is called with another class's object, as `json.JSONEncoder.encode(Source())`.
      `objects_given_to_libraries.py` follows arguments, not return values.
    - A module's namespace through `inspect.getmembers(function)`, `builtins.globals()` and `inspect.getmodule(function)` in the file of both classes.
    - The text of an annotation naming the member changes, which `__annotations__` (with the future import) and `annotationlib` show; undocumented.
- One checker for each [effect](docs/effects.md):
  - "A global is bound later, or under another name" is four modules called one by one.
    Make one function answer who can find a global by its name, used by Rename, Extract IIFE, the moves and Inline Function.
    `NOT_ASKED_YET` in [test_effects_are_checked.py](tests/test_effects_are_checked.py) lists what the moves skip: pickle (`check_no_saved_name`) and annotations kept as text.
  - Some checks match a string equal to a member's name, others a word in it (`words_in_text`).
    Use the word everywhere, equality only where a proof needs it; Move Static Member refuses computed `__slots__` and `__match_args__` meanwhile.
  - The semantic model takes a module-level or class-body name for that scope's binding.
    Let an occurrence say that it may also be a global, a builtin, or a later attribute, so every refactoring sees it.
  - List the assumptions of each safety argument about where code runs, each with a checker or limitation, starting with the table in effects.md; derive `callers_module.py` and `listed_files.py` from the running Python where its source shows them.

## Open decisions

From the passes of 2026-12-30; attacks are in the [corpus](docs/corpus.md) with a `limitation:` line naming this file.

- An annotation kept as text is evaluated in another module's globals: a dataclass field inherited there, `__annotations__` copied by a decorator or `functools.wraps`, a `TypedDict` base.
  Rename changes the text in one module, and the other lacks the name or has another.
  - ⭐ O1: Refuse to rename a global that such an annotation names when it may be evaluated elsewhere: the class has a subclass in another module, or anything spells `__annotations__`, `wraps`, `update_wrapper` or `__wrapped__`.
  - ❌ O2: Refuse every global named in an annotation under the future import: refuses most classes of typed code.
  - ❌ O3: Document it: the `TypedDict` case changes a result without an error.
- State on a moved function when its module is loaded twice other than as script and import (`runpy`, two paths, deletion from `sys.modules`).
  - ⭐ O4: Document it: a module loaded twice on purpose has two of everything.
  - ❌ O5: Refuse moves wherever `runpy`, file loading by `importlib`, or `sys.modules` deletion occurs: refuses every plugin loader.
- Extract Method refuses every selection in a workspace that spells `__builtins__`, since a function keeps the builtins of its `def` time.
  - ⭐ O6: Keep it: the word is rare, and nothing narrower is proven.
  - ❌ O7: Refuse only where the module binds it: other ways to set it need their own search.
  - ❌ O8: Document it: the program would run with builtins that its author replaced on purpose, as a sandbox does.
- Rename refuses every global where anything assigns `__class__`, since the object may be a module.
  - ⭐ O9: Keep it until the model can tell that it is not.
  - ❌ O10: Refuse only if the workspace also spells `sys.modules` or `ModuleType`: catches `import lib; lib.__class__ = Conf`, but not `importlib.import_module`.

## Testing and adversarial passes

- Run a new [adversarial pass](docs/adversarial-pass.md) over each ✅ refactoring until one is clean; none of [2026-12-30](docs/hazards.md#adversarial-passes) was, and [they need one to keep their ✅](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hardening.md#when-a-behavior-change-turns-up-later).
  Aim at what [effects.md](docs/effects.md) says is left, and at:
  - Functions asking which module calls them beyond `callers_module.py`: other packages, C, and a workspace `Enum` subclass called with names.
  - `__globals__` of a `types.FunctionType` function, `__code__` given to another function, `__kwdefaults__`, and when the `def` runs.
  - Observers of a global bound later or renamed, in Move Static Member and experimental refactorings, which don't ask all checkers yet.
  - A class that gets names from elsewhere: other packages' decorators, `__init_subclass__` of a Python base class, `type.__setattr__`, `vars(cls).update` through a proxy.
  - Listing files outside `listed_files.py`: `subprocess` with `ls` or `find`, `zipimport`, a path given to a package.
  - Python base classes in the derived table, with a name that it lacks.
- Rewrite the corpus programs to reach each builtin by `from builtins import len as Len` and `builtins.len`, and attack again.
  Add those that still change behavior to the corpus (mostly Extract Variable and Remove Unused Returned Value).
- Add `scripts/` tooling to compare two tool versions' verdicts on random places of real code; every stricter check needs it.
- Find out why refactorings stall for minutes on `asyncio` of the standard library.
- The [new random programs](docs/corpus.md#new-random-programs) never got Move Static Member or Make Method Static accepted.

## Types

Check with mypy as strictly as it can, beyond `--strict`.
All settings are on except two `disallow_any` ones, and `mypy.ini` suppresses the remaining findings.
Delete suppressions a few kinds at a time; unneeded ones are not reported.

1. Null checks and wrong types: `attr-defined`, `arg-type`, `union-attr`, `assignment`.
   Many have few causes, such as a call whose `func` an earlier function proved to be `ast.Attribute`.
1. `explicit-override`: once we require Python 3.12, mark with [Add Override Marker](docs/add-override-marker.md).
   Use the `python_version` of `mypy.ini` (`--python 3.12` also marks `visit_Num` and such, which mypy rejects for 3.15), leave out `tests/cases` and `tests/enumeration`, and first change `"abc"` in `tests/test_offset_shifter.py`, which is taken for `collections.abc` and causes refusals.
1. `explicit-any` and `no-any-return`: give types that say more than `object`.
   Next: the `request` of `commit_message`, `batch`, `selection_pattern` and the descriptors, then a `TypedDict` for the report of `doctor`.
   Then turn on `disallow_any_decorated`, mostly one refactoring decorator.
1. Check `tests` too.
1. Decide about `disallow_any_expr`: unrealistic for all of `src` (`ast.iter_fields`, computed `getattr`, `json.loads`, `argparse` give `Any`), but possible for modules using none of these.

## Bugs and missing refusals

- Rename of a method crashes with `TypeError` on Python 3.9 and 3.10 when a hint, base class or `isinstance` names a standard library type with arguments, which counts as a class there but not for `issubclass`; only `distutils.dist._OptionsList` of setuptools is known; refuse.
- Only the check after the edit (`internal-verification-failed`) catches:
  - Extract Method: a function with `from pkg import sub` and `import pkg.sub.deep`, where `pkg/sub/__init__.py` runs a statement.
  - Extract Method: a selection inside 200 nested parentheses, to which the call adds one.
  - Move Static Member: a file that imports the target class and rebinds its name at module level, as `for Target in (1,): pass`.
- `standard_modules.py` lists what any supported Python loads at startup, so on a newer Python a root `types.py`, `collections.py`, `functools.py`, `keyword.py`, `operator.py` or `reprlib.py` gets no module name, and `import types` is taken for Python's, though Python loads the file.
  Make it depend on the checked version.
- Add Type Annotation with `typeImports` and Extract Object from Arguments import `typing` or `dataclasses` even where a workspace file hides a module that these load, such as `reprlib.py`.
  Add Override Marker refuses that with `modules_loaded_with_typing.py`; `dataclasses` needs its own list.
- Add and Change Type Annotation accept a property that a library gets as a value (`show(Order.total)`), though it could read the annotations through `fget`.
- Convert to Instance Method crashes before Python 3.12 on a function line with only a backslash at its start (`_names_spelled_in`).
- The npm launcher ignores a `.venv` that is not activated and uses `python3` from `PATH`, so Move to Module can create a module that hides an installed package.

## Unneeded refusals and missing support

General:

- The checks of 2026-12-30 are broad on purpose, and refuse:
  - Extract Method: every selection where the workspace spells `__builtins__`.
  - Extractions and moves: every call of `namedtuple`, `Enum`, `TypeVar` and relatives.
  - `createTarget`: every workspace that lists files.
  - Rename: a local that an annotation names under the future import, even in a function, where nothing reads it.
  - Extract IIFE: every module variable that any annotation or type string names.
- One unparsable (Python 2) file stops every refactoring (`file-not-parseable`); only Remove Unused Import has `--exclude`.
- Adding or renaming a module-level name is refused for every name of a module where any file mentions `__path__` (as plugin loaders using `pkgutil.iter_modules` do), and for a name that a data file of the package starts with (`rates.txt`).
  Distinguish reads of `__path__` from changes, and modules from data files.
- A workspace with `__main__.py` is refused as part of a project when a repository file outside it says `import __main__`.
- An import by a name that means nothing from the root (`from shop import Order` for `backend/shop.py`) is refused where it would change; follow it when only one file and no installed module has the name.
- Refuse cleanly when the repo uses a language version the analyzer cannot parse, or lacks a needed build tool.
- [The Python version](docs/command-line.md#the-python-version) is asked for where it could be known:
  - A test fixture project, such as `tests/data/app/pyproject.toml`, counts.
  - Running on Python 3.10 or earlier, the `pyproject.toml` reader does not read inline tables, multi-line strings, or escapes.
  - Four-part versions and post-releases (`~=3.8.0.0`) are not read.
  - `[tool.riktig]` in `riktig.toml`, which wants `python` alone, is silently ignored.
- `visible-outside-workspace` does not follow a star import that makes a private module's name public.
- Stubs (`.pyi`): Rename refuses a name that one may declare (`name-in-a-stub`), and could change it there.
  Refactorings that move, remove, or re-sign definitions leave stubs outdated without a warning.
- Refactorings that must find every call (Reorder Parameters, Replace Parameter with Value) refuse most functions of projects with one computed `globals()`, `exec`, `sys.modules` or `f_globals` (toolz, boltons, flask), or a doctest naming the function.
  Measure acceptance with valid orders (no parameter without a default after one with).
- Performance benchmark (`perf/`): add the 100k project.
  Rename refuses a much-used module-level name in every project of 15,000 lines or more tried: `dynamic-access-possible` for `from m import *`, `inspect.getmembers`, `exec` and `getattr` anywhere, even only in tests; `binding-would-change` for class bodies with an unknown metaclass, and the builtin check.
  Pendulum is the 10k project.

Rename:

- `allowImportModuleAccess` lifts every use of a module as a value (such as `attrgetter("total")(lib)`), not only `import_module`.
- `allowOpenClass` accepts a method used as a default value without the `open-class` warning.
- Refuses `f"{order['total']=}"`, as it does not copy quotes into the literal part.
- Warns about, and for attributes refuses, any string literal equal to the name, even where nothing looks a name up.
- Refuses attributes other than methods and `self.name` of a closed class, and every `__private` name.
- Refuses methods in most projects of a few thousand lines (1 of about 530 methods in 11 packages, even with `allowOpenClass`): `.name` on a parameter, item, or `self.order`; a base class from another package; computed `getattr`, `__class__`, or `type(x)` anywhere.
  `self.order = Order()` as the only assignment could prove the type.
  With `trustTypeHints`, class shape refuses instead; the Spec's to-do list ranks what helps most.
  Needless refusals, most frequent first (of 749 methods in nine packages): a nested class or one under `if` (77, each with another reason too); a dataclass (at most 5 with a class keyword, decorator or type parameter); and, only in attack programs, an Enum member (`Color.RED.total()`, `for c in Color`) and the variable of `except OrderError as e`.
- Refuses a method:
  - `K.show()` of a class method when a sibling has a plain method `show`.
  - With a label such as `"Order.total"` in a string, or a string method's name on a string not from a literal or `str(x)`.
  - In every workspace that uses `self.__dict__ == other.__dict__` or `sys.modules`, calls `pickle.loads` or another function that can hand out classes, or replaces a standard library class, even briefly in a test (`datetime.datetime = MockDate`).
  - With a class body decorator or value that another package may give.
  - With `json.dumps(x, default=lambda o: o.total())`, `copy.copy(x).total()`, `pickle.dumps(Order())` (pickle looks up only dunder names), or a non-literal format string, even if hints say it formats only numbers or text.
  - Of a class that an annotation names.
  - With `typing.overload` (15 of 749 methods), a dataclass (25, 4 properties), or `cost = property(total)` (1).
  - With `case Order(total=t)`, `cached_property` with an `except ImportError` fallback, `typing_extensions.override`, `functools.singledispatchmethod`, `@Order.total.setter` in a subclass, or `Order.total.cache_clear()`.
  - In a test class, with `Base.__init__(self, size)` elsewhere in the family, though `Base` is no `unittest.TestCase` (cachetools).

Move Static Member:

- Refuses `import a` with `a.Source.f(1)` (`reference-not-movable`), though the specification asks for references through the module name.
- Refuses a static method that uses an imported module such as `math`, even if the target imports it too, also with `allowImportChanges`.
- Needs `allowImportChanges` for every `@staticmethod` when the target module may not be imported yet, as decorating runs code at import.
- Refuses a member that shares its line with another.
- Refuses when `type` is used anywhere, or another class body binds the member's name.
- Refuses, as does Rename of `self.name`, an object only passed through a library (`Thread(target=run, args=(order,))`, `executor.submit(run, order)`); attributes are followed by name alone, except `self.name` in another closed class.

Extract Method:

- Takes `class _:` for one that mangles private names, an async generator expression for `await`, a class inside the selection whose method calls `super()` for a class cell, and `global G` assigned inside the selection for a global write.
- Refuses a nested `def` capturing a parameter that never changes (`declaration-escapes`), though the lambda form is accepted.
- Takes a variable assigned under `if 1:` or before `break` in `while True:` for possibly unbound.
- Refuses expressions in f-string fields, statements after `;` or on the line of `if a:`, and type alias statements.

Extract IIFE:

- Refuses (with Extract Method) a variable that only unreachable code reads, which could be passed.
- Refuses module-level assignment of `__version__`, `__author__` or other dunders, and names that a class body with a third-party base reads.
- Treats a list or object that the program makes as unknown once an outside function gets it (`monkeypatch.setitem`, `weakref.ref`).
- Takes a local type alias for possibly unbound.
- Refuses assignments in `with lock:` over a plain lock; only builtin `open` is known not to suppress exceptions.
- Refuses reassigning a variable that a type alias or generic class body uses, even if that cannot run during the selection.

Other extractions:

- Extract Method and Extract IIFE return an unread variable whose value may act when freed (as for `lead = first - second`); Remove Unused Returned Value removes it, with `allowEarlierRelease`.
- Extract Variable:
  - Worth doing soon: `names.append(item.name)` and `log.info(item.name)` as the first occurrence are refused (`evaluation-order-changes`) even with `--allow-attribute-reads`, since `names.append` is evaluated first.
    The order cannot be seen unless looking up `names.append` changes the value or raises.
  - `--all` on `item.name` needs `--allow-attribute-reads` even where provably nothing changes it (as in the Gilded Rose's `update_quality`).
  - Refuses a new name that the function already uses (`name-already-used`), so it cannot give each branch the `cost = ...; res["cost"] = cost` that Consolidate Duplicate Conditional Fragments needs (the `lift-pass-cost` kata).
    Allow it where no read can see the reuse.
- `--all` of Extract Variable and Extract IIFE refuses replaceable occurrences: in a plain f-string field without `=`, in a comprehension or lambda that runs at once, and in both `if` branches for a literal or name.
- Extract Constant refuses a list assigned to a local that is only indexed (`mutable-literal-may-escape`).

Other refactorings:

- Remove Dead Assignment refuses `temp = 0` when a later assignment precedes every read (`variable-is-used`); Split Variable first helps.
- Move Statement into Branches refuses `if a: return None` on one line though that branch gets no copy.
- Make Method Static refuses a parenthesized first argument (`self.scaled((x))`).
- Replace Duplicate Function refuses `keep` in another file.
- Reorder Parameters refuses methods and `__init__`; Extract Object from Arguments' closed-class checks could allow some.
  Attack it until a pass is clean, also with stubs, `atexit`, `signal`, pytest plugins and Pythons before 3.15.

## Add Type Annotation

- Refused, from a trial on 30 places of our source with the types of #96:
  - A function with `@x.setter` on an `x = property(f)`.
  - A method whose name another class's method has and uses as a value.
  - `__init__` and module variables where a string such as `"__annotate__"` is in a set used beyond comparing (as in `annotation_readers.py`).
  - Variables in the body of a certainly plain class.
- On this repo, both annotation refactorings give `file-not-parseable` for uncompilable cases; run on a copy without `tests/cases`.
- Takes 17 seconds per function; type several in one run.
- A second trial, on 30 of 174 places that mypy reports, adds:
  - A method of an `ast.NodeTransformer` subclass, which only calls its methods.
  - Three methods of `ClassFamilies`, whose object is kept in `AnalyzedWorkspace.cache`, said to be outside the workspace.
- A trial removing types with `Any` at 40 places got 28 accepted and 12 `annotations-may-be-read`:
  - 7 as `json.dumps` or `dict.fromkeys` is said to get the object.
    Knowing more standard functions does not help, as the next call (such as `doctor.describe`) refuses; `json` may mean something else, since tests replace module globals by name.
  - 5 for `functools.wraps`, `dataclass(frozen=True)`, `monkeypatch.setitem` in a test, and a class held by a parameter.
- The search refuses where it cannot tell what a call calls, even with no library in sight; a prototype that goes on accepted 811 of 1165 methods in `src` instead of 665, unchecked for safety.

## Change Type Annotation

- Run an [adversarial pass](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hardening.md#5-adversarial-pass) by another model than the author, also trying `allowAnnotationReaders` and `typeImports` here and in Add Type Annotation; add the attacks to the [corpus](docs/corpus.md).
- The corpus's random programs don't try it, as they have no types.
- With `allowAnnotationReaders`, only the first library use of the class is warned about.
- Class variables are refused when a base or subclass is plain too, and for a value that is a name or call.

## Add Override Marker

- Add it to the corpus's random programs and to FuzzTesting's `find_refactoring_sites.py`.
- `why_a_new_import_may_fail` in `imports_of_another_file.py` (used by the moves) accepts a package import in a module that a script imports by short name, where it fails; `_why_not_only_a_part_of_its_package` in `agreed_marker.py` catches that.
- Read the dependencies of Poetry, `setup.cfg` and `setup.py`; now `typing_extensions` counts only from `[project]`.
- Bug: a `sys.meta_path` finder or replaced `builtins.__import__` sees the new import; decide to refuse or document.
- Bug: `shop.base.Price` is taken for the class in `shop/base.py` even where `shop/__init__.py` rebinds `base`, so a method can wrongly get a marker; `name_meanings.py` decides that for every refactoring.
- Decide whether `del Price.total` or `delattr(Price, "total")` makes the member uncertain, as `del total` in the class body does.
- Decide whether classifiers such as `Programming Language :: Python :: 3.8` declare a version; now such a project gets `from typing import override` when checked against 3.12 or later.
- Then run another [pass](docs/hazards.md#adversarial-passes); the first was not clean.

## Other

- Change and Remove Comment: answer the [hazards](docs/hazards.md), run an [adversarial pass](docs/adversarial-pass.md) by another model than the author, and add them to the corpus's random programs.
- Make the tool [standalone](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/correctness-and-refusal-principles.md#standalone): an executable that starts without Python, then runs the analysis with the chosen version.
- Windows before Python 3.15: check that output outside the code page (a non-ASCII name in a commit message) can be piped; else write UTF-8.
- Refusals name options as in requests (`allowFewerEvaluations`); name the flag (`--allow-fewer-evaluations`) too, as Java and TypeScript do.
- `expression-not-stable` is hard to read: say first that the expression could change between occurrences, and which option accepts that.
- `pattern-not-found` and `pattern-ambiguous` show the pattern as a Python literal (`\n` as `\\n`); show it as given.
- `npm install -g github:RiktigRefactor/RiktigRefactor.Python` leaves a broken link (npm 10, Node.js 22); the `main.tar.gz` URL works.
- `riktig-py doctor` says `npm install --global` to update PyPI installations too.
