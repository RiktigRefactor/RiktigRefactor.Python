# To do

## Remaining work

- Run on the last 4 minor versions of Python only (3.12 to 3.15 now, 3.13 to 3.16 once 3.16 is released), so that the code can use newer Python.
  For an older target, the engine then runs on the newest installed version of these, and a small probe on the target's Python.
  `Target` in [target_python.py](src/riktigrefactor/target_python.py) is the first step; next:
  1. Move the rest of what depends on the target's version behind `Target`:
     - Which modules the standard library has: `STANDARD_LIBRARY_MODULES` in `standard_library.py`, a constant that 18 other modules read.
       `source_files.py` and `enclosing_project.py` do so before there is a `Workspace`, so they need the target first.
       Decide what a module that only the target has, or only the running Python, means there.
     - Keywords, for the check of a new name: `keyword.iskeyword` in the 10 modules that `NOT_MOVED_YET` in [test_only_the_target_knows_its_version.py](tests/test_only_the_target_knows_its_version.py) lists, and `soft_keywords.py`.
       Most of them check the name in a function that does not get the workspace.
     - The tables in `names_looked_up.py` and `implicit_submodules.py`, which are constants of the module with more entries for Python 3.5 and 3.6.
     - Which code parses: `syntax_trees.parse` is also given pieces of code, such as types in strings, which a newer Python may accept and the target not.
     - `simplify_constant_condition.py` evaluates conditions made of literals with the running Python, where a warning counts as an error.
       Decide whether that needs the target, as only the warnings differ between versions.
  1. Let `Workspace.load` take the target: it uses the running Python.
  1. Write the probe, which shares its code with the answers that `Target` gives in the same process, and passes a `RecursionError` on.
     The answers about the standard library are in `library_of_the_running_python.py` and `module_attributes.py`.
     The process must live as long as the `Target`: a class that no name leads to, such as a base class written in C, gets a description that only this process can look up.
     `is_subclass` passes the `TypeError` of `issubclass` on, which it raises for some protocols; an annotation holds constants that JSON lacks, such as `bytes`; and `has_module` is about what is installed for the target, not only its standard library.
     Many questions are about one object or one name, so measure how long asking another process takes, and ask for several at once if that is slow.
  1. Compare the verdicts with and without the probe, on the same version, for all test cases and the corpus.
  1. Raise the minimum to the last 4 versions, and delete `npm/older_python*.py` and what only repairs the syntax trees of older versions, such as `syntax_trees_before_python_3_8.py`.
- Recognize functions under any name: `uses_of` in `name_meanings.py` finds every use, and Rename's checks ask it.
  Still to route: the checks of the other refactorings, which the baseline in [tests/test_no_new_spelling_checks.py](tests/test_no_new_spelling_checks.py) lists.
  - Add Type Annotation still finds `get_type_hints`, `get_annotations`, `getfullargspec`, `create_autospec` and `singledispatch` by their spelling.
  - A function that is only passed on or bound to an object is still missed: `map(other, [0])` after `other = sys._getframe` for Inline Function, `log = logging.getLogger("a").warning` for Introduce Parameter, and `map(setattr, ...)`, `partial(setattr, item)` and `object.__setattr__` in a variable for Extract Variable and Remove Unused Returned Value.
  - Where a check allows something because of what a function is, add `certainly_is(file, node, AllowedPaths)`, and replace `dotted_path_of` and `origin_of_expression` with it.
  - `names_set_by_spelling.py` and `semantics.py` find code that sets globals by its spelling first, and by `uses_of` only where the program may use another name.
    With `uses_of` alone there would be one way, but it would read every workspace twice.
- Bug: some changes of behavior are still accepted:
  - Remove Unused Import of `from pkg.sub import X` where `vars(pkg)`, `dir(pkg)`, `pkg.__dict__.get("sub")`, or `"sub" in globals()` in the package's `__init__.py` needs the import.
  - Inline Function where `setattr` or a patch replaces the function through a variable, a parameter or a loop variable that holds its module.
  - Move to Module of a function whose body reads `tb_frame.f_code.co_filename`.
- Bug: Rename of a method crashes with a `TypeError` with Python 3.9 and 3.10 when a hint, a base class or an `isinstance` names a type with arguments of the standard library, which counts as a class there but not for `issubclass`.
  The only one known is `distutils.dist._OptionsList` of setuptools; it should refuse.
- Rewrite the programs of the corpus so that they reach each builtin by `from builtins import len as Len` and by `builtins.len`, and run the attacks again.
  Before `uses_of` was there, 21 and 17 attacks changed behavior, mostly on Extract Variable and Remove Unused Returned Value; check which are left, and add those to the corpus.
- Add a script to `scripts/` that runs a refactoring on random places of real code with two versions of the tool, and lists each verdict that differs.
  Every change that makes a check stricter needs it, and it was written anew each time.
- Find out why refactorings stall for minutes on the package `asyncio` of the standard library, which was left out of these comparisons.
- Check the types with mypy as strictly as it can: beyond `--strict`, every setting that makes Python more like C#.
  All of these settings are on, except the two `disallow_any` settings below, and `mypy.ini` suppresses the 559 findings that are left, in 65 of the 173 files of `src`.
  Next, one kind of finding or a few at a time, deleting their suppressions.
  Nothing reports a suppression that no finding needs any more, so look for those by hand each time: run mypy without the suppressions and compare.
  1. Null checks and wrong types: `attr-defined` (102), `arg-type` (117), `union-attr` (54) and `assignment` (12).
     Many have a few causes, such as a call whose `func` is certainly an `ast.Attribute`, which an earlier function checked.
  2. `explicit-override` (54), like `override` in C#: once the oldest Python that we run on is 3.12, mark them with [Add Override Marker](docs/add-override-marker.md), which then adds the import from `typing`, and delete the suppressions.
     A trial on a copy with `requires-python = ">=3.12"` marked all 54, but give it the `python_version` of `mypy.ini`: with `--python 3.12` it also marks 5 methods such as `visit_Num`, which mypy rejects for 3.15.
     Leave out `tests/cases` and `tests/enumeration` there, and first change the string `"abc"` in `tests/test_offset_shifter.py`, which is taken for a use of `collections.abc` and refuses 5 of the 54.
  3. `Any`, which is like `dynamic` in C#: `explicit-any` (173) and `no-any-return` (29).
     Give a type that says more: `object` instead of `Any` lowers the count and helps nobody.
     Next: the `request` of `commit_message`, `batch`, `selection_pattern` and the descriptors, then a `TypedDict` for the report of `doctor`.
     Then turn on `disallow_any_decorated` (38 more), most of which come from one decorator of the refactorings.
  4. `tests`, which is not checked yet: 1762 findings in 90 of 102 files with these settings, of which 1439 are functions without types and calls of them; without `--strict` there are 141.
  5. Decide about `disallow_any_expr` (4415 more), which is not realistic for all of `src`: `ast.iter_fields`, `getattr` with a computed name, `json.loads` and the arguments of `argparse` give `Any`.
     It could be on for the modules that use none of these.
- Bug: [decide about a file that the program runs with `exec`](https://github.com/RiktigRefactor/RiktigRefactor.Python/issues/109), which Extract Method and Rename can break.
- The [new random programs](docs/corpus.md#new-random-programs) never got Move Static Member or Make Method Static accepted, so they don't test these yet.
- Later: [decide whether Extract Method refuses in code that `__del__` runs](https://github.com/RiktigRefactor/RiktigRefactor.Python/issues/105).
- Run a new [adversarial pass](docs/adversarial-pass.md) over each ✅ refactoring (Rename, Extract Non-capturing Lambda / IIFE, Extract Method and Move Static Member) until one is clean: none of the [four passes of 2026-12-30](docs/hazards.md#adversarial-passes) was, so [they need one to keep their ✅](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hardening.md#when-a-behavior-change-turns-up-later).
  Give the attacker [effects.md](docs/effects.md), and aim at what it says is left, and at the checkers that are new:
  - Functions that ask which module calls them, beyond the list in `callers_module.py`: of other packages, of C, and a class of the workspace that is based on `Enum` and called with names.
  - Other things that a function object has and the code around it lacks: `__globals__` of a function made with `types.FunctionType`, `__code__` given to another function, `__kwdefaults__`, and when the `def` runs.
  - Observers of a global that is bound later or renamed, in Move Static Member and the experimental refactorings, which do not ask all checkers of that effect yet.
  - A class that gets names from elsewhere: decorators of other packages, `__init_subclass__` of a base class of Python, `type.__setattr__`, `vars(cls).update` through a proxy.
  - Listing files by means outside `listed_files.py`: `subprocess` with `ls` or `find`, `zipimport`, a path given to another package.
  - Base classes of Python that the derived table has, with a name that the table lacks.
- Open decisions from the passes of 2026-12-30, each with the attacks that show it (directories under `passes/` of the session; the programs are in the [corpus](docs/corpus.md) with a `limitation:` line that names this entry):
  - An annotation kept as text is evaluated in the globals of another module: a dataclass field that a subclass in another module inherits (`py-rename-2026-12-30/break-it-python-r32/3265_dc_init_natural_2`), `__annotations__` copied by a decorator or `functools.wraps` (`3181`, `3274`), and a `TypedDict` base (`3183`).
    Rename then changes the text in one module, and the other module has no such name, or another one.
    - ⭐ O1: Refuse to rename a global that such an annotation names when the workspace shows a way to evaluate it elsewhere: a class with the annotation has a subclass in another module, or anything spells `__annotations__`, `wraps`, `update_wrapper` or `__wrapped__`.
    - ❌ O2: Refuse every rename of a global that an annotation names in a file with the future import. Sound without a search, but it refuses most classes of typed code.
    - ❌ O3: Document it as a limitation. The `TypedDict` case changes a result without an error.
  - State kept on a moved function when its module is loaded twice in another way than as the script and by import: by `runpy`, by two paths, or after it is dropped from `sys.modules` (`py-move-2026-12-30/break-it-python-r26/1222_state_double_path`, `1223_state_fresh_import`).
    The script that is also imported is refused now, for every member.
    - ⭐ O4: Document it as a limitation: a module that is loaded twice on purpose has two of everything, and nothing in a plain import shows it.
    - ❌ O5: Refuse a move to another module wherever the workspace uses `runpy`, `importlib` to load a file, or deletes from `sys.modules`. It refuses every project with a plugin loader.
  - Extract Method refuses every selection in a workspace that spells `__builtins__`, since a function keeps the builtins that its module has when its `def` runs.
    - ⭐ O6: Keep it: the word is rare, and nothing narrower is proven.
    - ❌ O7: Refuse only where a statement of the module binds it. `lib.__builtins__ = {}` from another file, and `globals()["__builtins__"]`, then need their own search.
    - ❌ O8: Document it as a limitation. The program then runs with builtins that its author replaced on purpose, as a sandbox does.
  - Rename refuses every global of a workspace where anything assigns `__class__`, since the object may be a module, whose class answers names before its globals.
    - ⭐ O9: Keep it until the model can tell that the object is no module.
    - ❌ O10: Refuse only where the workspace also spells `sys.modules` or `ModuleType`. A module object comes by other ways too, such as `import lib; lib.__class__ = Conf`, which this would catch, and `importlib.import_module`, which it would not.
- Bug: behavior changes that the passes of 2026-12-30 found and that are still accepted (in the corpus with a `limitation:` line that names this entry):
  - Extract Non-capturing Lambda / IIFE: `type(super())()` in the selection, where `super` comes through an object (`py-iife-2026-12-30/break-it-python-r26/453_bi_super_type`, `454`).
    `uses_of` does not follow a function through `type(x)`.
  - Extract Method: `isinstance(o, P)` with a protocol that is not runtime-checkable, in a function whose `__module__` is set to `abc` or `functools`, which `typing` exempts (`py-method-2026-12-30/break-it-python-r18/0039_mod_protocol`).
  - Move Static Member: a class or function that the moved body defines records the module, and pickle finds it by a `__qualname__` that the program set (`py-move-2026-12-30/break-it-python-r26/0246_pickle2_exception`, `0247`); Move to Module refuses every such body.
  - Move Static Member: a class that a method of the workspace returns to a library, as a loader's `create_module` does (`1044_cb_07_S` and 9 more), `namedtuple._make` and `types.new_class` (`hook_nt_make`, `hook_types_new`), and a method of a base class of Python called with an object of another class, as `json.JSONEncoder.encode(Source())` (`0967_duck_unbound_json_src` and 3 more).
    `objects_given_to_libraries.py` follows arguments, and not what a method returns to its caller in a library.
  - Move Static Member: the namespace of a module through `inspect.getmembers(function)`, `builtins.globals()` and `inspect.getmodule(function)` in the file of both classes (`0292_sideways_20`, `1200_ns_05`, `1214_ns_19`).
  - Move Static Member: the text of an annotation that names the member changes, which `__annotations__` shows under the future import, and `annotationlib` as a string (`0046_future_annot_text_printed`, `0047`, `0992`, `0996`, `0997`); the attacker took it for a limitation, and it is not documented.
- Missing refusals that only the check after the edit caught (`internal-verification-failed`), found by the passes of 2026-12-30:
  - Extract Method: a function with `from pkg import sub` and `import pkg.sub.deep`, where `pkg/sub/__init__.py` runs a statement (`py-method-2026-12-30/break-it-python-r18/4131_impm_print_only`).
  - Extract Method: a selection inside 200 nested parentheses, to which the call adds one (`1867_parens200`).
  - Move Static Member: a file that imports the target class and binds its name again at module level, as `for Target in (1,): pass` does (`py-move-2026-12-30/break-it-python-r26/0333_use_rebind`).
- One checker for each [effect](docs/effects.md), which the passes of 2026-12-30 showed is missing:
  - "A global of a module is bound later, or under another name" is still four modules that each refactoring calls one by one.
    Make one function that answers who can find a global by its name, and let Rename, Extract Non-capturing Lambda / IIFE, the moves and Inline Function ask only that.
    Move Static Member does not ask about pickle (`check_no_saved_name`) or annotations kept as text; `NOT_ASKED_YET` in [test_effects_are_checked.py](tests/test_effects_are_checked.py) lists these.
  - A string names a member when it is equal to the name in some checks, and when it has the name as a word in others (`words_in_text`).
    Use the word everywhere, and equality only where a proof needs it; Move Static Member refuses computed `__slots__` and `__match_args__` instead for now.
  - The semantic model takes a name at module level or in a class body for the binding of that scope.
    Let an occurrence there say that it may also be a global, a builtin, or an attribute that the class or the module gets later, so that every refactoring sees it; now Rename and the extractions each check for it.
  - Write the assumptions of each safety argument about where code runs as a list with a checker or a limitation for each line, starting with the table in effects.md, and derive `callers_module.py` and `listed_files.py` from the running Python as far as its source shows them.
- Options, found by the pass on Rename: `allowImportModuleAccess` lifts every use of a module as a value, such as `attrgetter("total")(lib)`, and not only `import_module`; and `allowOpenClass` accepts a method that is used as a default value without the warning `open-class`.
- The npm launcher ignores a `.venv` that is not activated and uses `python3` from `PATH`, so Move to Module can create a module that hides an installed package.
- [The Python version](docs/command-line.md#the-python-version) is asked for where it could be known:
  - A project that is only a test fixture, such as `tests/data/app/pyproject.toml`, counts as one of the workspace.
  - Started with Python 3.10 or earlier, the reader of `pyproject.toml` does not read inline tables (`project = {...}`), strings of several lines, or escapes.
  - Versions of four parts and post-releases, such as `~=3.8.0.0`, are not read.
  - `[tool.riktig]` in `riktig.toml`, which wants `python` alone, is ignored without a word.
- Performance benchmark (`perf/`): add the 100k project.
  Rename refuses a module-level name that many files use in every project of 15,000 lines or more that was tried, with up to 40 candidate names each (prompt_toolkit, pip, sqlfluff, LibCST, rich, black, jedi, scrapy, werkzeug, urllib3, click, starlette, isort and others).
  The reasons: `dynamic-access-possible` for `from m import *`, `inspect.getmembers`, `exec` and `getattr` anywhere in the workspace, even when only a test uses it; `binding-would-change` for a class body that looks the name up when the metaclass is not known, and for the builtin check.
  Pendulum (12,333 lines in `src/`) is the only project of 10,000 lines or more where a class used in several files passes; it is the 10k project.
- Refusals that are not needed, found by an adversarial pass:
  - Move Static Member refuses `import a` with `a.Source.f(1)` (`reference-not-movable`), though the specification asks for references through the name of the module, and a function that uses `math` when both modules import it, also with `allowImportChanges`.
  - The checks of 2026-12-30 are broad on purpose: Extract Method refuses every selection where the workspace spells `__builtins__`, the extractions and moves every call of `namedtuple`, `Enum`, `TypeVar` and their relatives, `createTarget` every workspace that lists files, Rename a local that an annotation names under the future import, also in a function, where nothing reads it, and Extract Non-capturing Lambda / IIFE every module variable that any annotation or type string of the workspace names.
  - Extract Method takes `class _:` for a class that mangles private names, an async generator expression for `await`, a class wholly inside the selection whose method calls `super()` for a class cell, and `global G` with its assignment wholly inside the selection for a write of a global; it refuses a nested `def` that captures a parameter that never changes (`declaration-escapes`) where the lambda form is accepted.
  - One file of the workspace that does not parse, such as a Python 2 script, stops every refactoring.
  - Every refactoring that adds or renames a module-level name refuses every name of a module where any file of the workspace mentions `__path__`, as a plugin loader that runs `pkgutil.iter_modules(pkg.__path__)` does, and a name that a data file of the package's directory starts with, such as `rates.txt`.
    Telling code that only reads `__path__` from code that changes it, and importable entries from data files, would allow them.
  - Extract Method takes a variable assigned under `if 1:` or before `break` in `while True:` for possibly unbound; and it refuses every expression in an f-string field, statements after `;` or on the line of `if a:`, and a type alias statement in the selection.
    A nested `def` or class whose annotations mention a local that does not change is extracted; it is refused (`declaration-escapes`) only when the rest of the function uses it, which is needed, since its `__qualname__` would name the new function.
  - Extract Method and Extract Non-capturing Lambda / IIFE return a variable that nothing reads when its value could be an object that does something when it is freed, such as `lead = first - second` for parameters, which gives `lead, result = ...`; Remove Unused Returned Value removes it afterwards, with `allowEarlierRelease`.
  - Extract Constant refuses a list that is assigned to a local which is only indexed (`mutable-literal-may-escape`), and Remove Dead Assignment refuses `temp = 0` where a later assignment comes before every read (`variable-is-used`); Split Variable first helps with the second.
  - Make Method Static refuses a call with parentheses around its first argument, such as `self.scaled((x))`, which it could keep.
  - Extract Method and Extract Non-capturing Lambda / IIFE refuse a variable that only unreachable code reads, which could be passed.
  - Extract Non-capturing Lambda / IIFE refuses statements at module level that assign `__version__` or `__author__`, as it does for every dunder name, and names that a class body with a third-party base class reads.
  - Extract Non-capturing Lambda / IIFE takes a list or object that the program makes for one that may hold anything once a function outside the workspace gets it, such as `monkeypatch.setitem` or `weakref.ref`, and so returns it or refuses.
  - Move Static Member and Rename of `self.name` refuse an object that is only passed through a library, as in `Thread(target=run, args=(order,))` and `executor.submit(run, order)`.
    They follow attributes by name alone, so an attribute of the same name on another object counts too, unless it is `self.name` in another class that is closed.
  - Rename refuses `f"{order['total']=}"`, because it does not copy quotes into the literal part of the f-string.
  - Move Static Member refuses a static method that uses an imported module, even when the target module imports it too.
  - Move Static Member to another module needs `allowImportChanges` for every `@staticmethod` when the target module may not be imported yet, because a decorated definition counts as code that runs at import.
  - Move Static Member refuses a member that shares its line with another.
  - Rename warns about, and for attributes refuses, any string literal that equals the name, also where nothing looks a name up with it.
  - Move Static Member refuses when `type` is used anywhere in the workspace, and when another class body binds the member's name.
  - Rename refuses attributes other than methods and `self.name` of a closed class, and every `__private` name.
  - Rename refuses a method in most projects of a few thousand lines: of about 530 methods of 11 packages, it accepted one, also with `allowOpenClass`.
    The reasons: `.name` on a parameter, an item, or `self.order`; a base class from another package; a computed `getattr`, `__class__`, or `type(x)` anywhere.
    A type hint is no proof of what an object is, but `self.order = Order()` as the only assignment could be.
    With `trustTypeHints`, the receivers are mostly known, and the shape of the class refuses: in ten packages, the option alone accepts no method either.
    What would help most is ranked in the to-do list of the specification.
    Needless refusals that an attack found, those that would accept the most first (of 749 methods of nine packages, unless it says otherwise):
    a nested class and one under an `if` (77 together, but each has another reason too);
    a dataclass (at most 5 have a class keyword, a decorator or a type parameter);
    and, seen only in programs made for the attack: a member of an Enum (`Color.RED.total()`, `for c in Color`), and the variable of `except OrderError as e`.
  - Rename of a method refuses `K.show()` of a class method when a sibling class has a plain method `show`, a label such as `"Order.total"` in a string, a name of a method of a string where the string comes from anything but a literal or `str(x)`, every workspace that uses `self.__dict__ == other.__dict__` or `sys.modules`, calls `pickle.loads` or another function that can hand out classes, or replaces a class of the standard library, also by a subclass that a test puts there for a while (`datetime.datetime = MockDate`, as in schedule), and a decorator or value in the class body that another package may give.
  - Rename of a method refuses `json.dumps(x, default=lambda o: o.total())` and `copy.copy(x).total()`, since the parameter of a lambda and a copy may be any object; `pickle.dumps(Order())`, although pickle looks up only names with two underscores; and a format string that is not a literal, also where a hint says that all it formats are numbers or text.
  - Rename of a method refuses a class that an annotation names, and these, the most frequent first (of the 749 methods, 99 of asciinema and 845 of pip):
    `typing.overload` (15 methods); a dataclass (25, with 4 properties); `cost = property(total)` (1);
    and, in none of them: `case Order(total=t)`, `cached_property` with a fallback in `except ImportError`, `typing_extensions.override`, `functools.singledispatchmethod`, `@Order.total.setter` in a subclass, and `Order.total.cache_clear()`.
  - Rename of a method in a class of tests refuses `Base.__init__(self, size)` in another class of the family, although `Base` is not based on `unittest.TestCase` (3 methods of cachetools).
  - Extract Non-capturing Lambda / IIFE takes a local type alias for possibly unbound, and refuses assignments in the body of a `with` statement over a plain lock, such as two statements in `with lock:`; only a call of the builtin `open` is known not to suppress an exception.
  - Extract Non-capturing Lambda / IIFE refuses to assign a variable of the function again when a type alias or the body of a generic class uses it, even when that cannot run during the selection.
  - Move Statement into Branches refuses a branch on its header's line that would get no copy (`if a: return None`), although the branch does not change.
- Extract Variable refuses a new name that the function already uses (`name-already-used`), so it cannot give each branch the same `cost = ...; res["cost"] = cost` that Consolidate Duplicate Conditional Fragments needs; the `lift-pass-cost` kata starts after that step.
  Allowing it where reusing the name provably cannot change what any read of it sees (such as an `UnboundLocalError` or an earlier value) would close the chain.
- Worth doing soon: Extract Variable refuses `names.append(item.name)` and `log.info(item.name)` as the first occurrence, also with `--allow-attribute-reads` (`evaluation-order-changes`), because `names.append` is evaluated before the selection.
  Common in real code; the user already vouches that the read has no side effects, so the order cannot be seen, unless looking up `names.append` changes the value or raises.
- Extract Variable with `--all` on attribute reads such as `item.name` needs `--allow-attribute-reads` even where the tool could prove that nothing in between changes them: accept that without an option.
  `update_quality` of the Gilded Rose is the example: `Item` is a plain class of the workspace, and the method assigns only other attributes.
- `--all` of Extract Variable and Extract Non-capturing Lambda / IIFE refuses occurrences that could be replaced: in a plain f-string field without `=`, in a comprehension or lambda that runs at once, and in both branches of an `if` when the expression is a literal or a name.
- An import by a name that means nothing from the root, such as `from shop import Order` for `backend/shop.py`, is refused wherever a refactoring would have to change it.
  Where only one file can have the name, and it is not the name of an installed module, the import could be followed and changed.
- Replace Duplicate Function keeps only a function of the same file (`keep` in another file is refused).
- `visible-outside-workspace` does not follow a star import that makes a private module's name public.
- Make the tool standalone (see [principles](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/correctness-and-refusal-principles.md#standalone)): ship an executable that starts without Python, and then runs the analysis with [the version that is chosen](docs/command-line.md#the-python-version), as now.
- Windows before Python 3.15: check that output with characters outside the code page, such as a non-ASCII name in a commit message, can be piped; if not, write standard output as UTF-8.
- Refusals name an option only as in a request, such as `allowFewerEvaluations`; name the flag `--allow-fewer-evaluations` too, as Java and TypeScript do.
- `expression-not-stable` of Extract Variable is hard to read, also in `explain-refusal`: say first that the expression could change between its occurrences, and which option accepts that.
- `pattern-not-found` and `pattern-ambiguous` show the pattern as a Python literal, so `\n` comes out as `\\n`; show it as it was given.
- `npm install -g github:RiktigRefactor/RiktigRefactor.Python` leaves a broken link (npm 10 with Node.js 22); the URL of the `main.tar.gz` archive works.
- `riktig-py doctor` says to update with `npm install --global`, also for an installation from PyPI.
- Refuse cleanly when the repo uses a language version the bundled analyzer cannot parse, and when the repo's build tool is missing but needed.
- One Python 2 file, such as a test fixture, stops every refactoring in the workspace (`file-not-parseable`), and only Remove Unused Import has `--exclude`.
  RiktigRefactor.Python2 had to move its Python 3 code into a directory of its own for this.
- A workspace that has a `__main__.py` is refused as only a part of a project when a file of the repository outside it says `import __main__`, although that means the program that runs, which is rarely this file.
- Bug: Add Type Annotation and Change Type Annotation accept a property that a library gets as a value, as in `show(Order.total)`, although the library could read the annotations through `fget`.
- Add Type Annotation (its trial on 30 places of our own source, with the types of #96):
  - A function with `@x.setter` is refused where `x = property(f)` made the property, although it certainly is one.
  - A method is refused when another class has a method of the same name that is used as a value.
  - `__init__`, and a variable of a module, are refused where a string such as `"__annotate__"` is in a set that is used for more than comparing, as in our `annotation_readers.py`.
  - On this repository itself, both annotation refactorings give `file-not-parseable` for the cases in `tests/cases` that don't compile; run them on a copy without `tests/cases`, and copy the edited files back.
  - It takes about 17 seconds for each function of our own source, so 39 functions took 11 minutes; adding the types of several functions in one run would help.
  - Variables in the body of a class that is certainly plain.
  - A second trial, on 30 places chosen at random among the 174 that mypy reports, adds these, the most frequent first:
    - A method of a subclass of `ast.NodeTransformer` is refused, although it only calls its methods.
  - The three methods of `ClassFamilies` that were tried are refused, because an object of the class is kept in the `dict` `AnalyzedWorkspace.cache`, which is said to be from outside the workspace.
  - A trial on 40 random places in our source with a type that has `Any`, after removing that type: 28 were accepted, and the 12 others got `annotations-may-be-read`:
    - 7 because `json.dumps` (5) or `dict.fromkeys` (2) is said to get an object of the class.
      Knowing more functions of the standard library does not help: with both corrected, all 7 are refused for the next call on the way, such as `doctor.describe`.
      `json.dumps` is known already, but `json` may mean something else, since tests replace globals of modules by their names, and some call gets the string `"json"`.
    - 5 for others: `functools.wraps` (2), which copies the annotations, `dataclass(frozen=True)`, `monkeypatch.setitem` in a test, and a class held by a parameter.
  - The search refuses where it cannot tell what a call calls, also when nothing there is visibly from a library.
    A prototype that goes on there accepted 811 of the 1165 methods in `src`, instead of 665; it was not checked for safety.
- Add Override Marker:
  - The random programs of the corpus don't try it, and neither does FuzzTesting: add places to `find_refactoring_sites.py` there.
  - `why_a_new_import_may_fail` in `imports_of_another_file.py`, which Move to Module and Move Static Member ask, accepts an import of the package in a module that a script imports by its short name, where it fails; `_why_not_only_a_part_of_its_package` in `agreed_marker.py` finds that.
  - The dependencies of Poetry, `setup.cfg` and `setup.py` are not read, so `typing_extensions` counts only from `[project]`.
  - Bug: a finder in `sys.meta_path`, or a replaced `builtins.__import__`, sees the new import and what it loads; decide whether a workspace that sets one is refused, or this is a limitation.
  - Bug: `shop.base.Price` is taken for the class of the module `shop/base.py` where `shop/__init__.py` binds `base` to something else after importing the module, so a method can get a marker though the base class that the program uses lacks the member.
    [name_meanings.py](src/riktigrefactor/name_meanings.py) decides that, for every refactoring.
  - Decide whether `del Price.total` or `delattr(Price, "total")` in the workspace makes the member uncertain, as `del total` in the body of the class does; now only the body counts.
  - Decide whether classifiers such as `Programming Language :: Python :: 3.8` count as a declared version; now a project with only these gets `from typing import override` when it is checked against 3.12 or later.
  - Run the next pass after these, since [the first one](docs/hazards.md#adversarial-passes) was not clean.
- Bug: Add Type Annotation with `typeImports` and Extract Object from Arguments add an import of `typing` or `dataclasses` where a file of the workspace hides a module that these load, such as a `reprlib.py` next to the program, which then runs or fails.
  Add Override Marker refuses that with [modules_loaded_with_typing.py](src/riktigrefactor/modules_loaded_with_typing.py); `dataclasses` needs its own list.
- Bug: [standard_modules.py](src/riktigrefactor/standard_modules.py) lists what any supported Python has loaded at its start, so with a newer Python a file `types.py`, `collections.py`, `functools.py`, `keyword.py`, `operator.py` or `reprlib.py` at the root gets no module name, and `import types` is taken for the module of Python, though Python loads the file.
  Every refactoring that follows an import is affected; the list should depend on the version that is checked.
- Change Type Annotation:
  - Run an [adversarial pass](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hardening.md#5-adversarial-pass) by another model than the one that wrote it, and add its attacks to the [corpus](docs/corpus.md).
  - The random programs of the corpus don't try it, as their functions have no types.
  - The adversarial pass should also try `allowAnnotationReaders` and `typeImports`, for this and for Add Type Annotation.
  - With `allowAnnotationReaders`, only the first place where a library gets an object of the class has a warning, since the search stops there.
  - Variables of a class are refused for a base class or a subclass that is plain too, and for a value that is a name or a call.
- Reorder Parameters refuses methods and `__init__`; the checks of Extract Object from Arguments for closed classes could allow some.
  Run adversarial passes on it until one finds nothing, also with stubs, `atexit`, `signal`, pytest plugins and older Pythons than 3.15.
- Refactorings that must find every call, such as Reorder Parameters and Replace Parameter with Value, still refuse most functions of a project where one place uses `globals()` with a computed name, `exec`, `sys.modules`, or `f_globals`, as in toolz, boltons and flask, or where a doctest names the function.
  Measure how often it accepts with orders that are valid: not one that puts a parameter without a default after one with a default.
- Update stub files (`.pyi`): Rename refuses a name that one may declare (`name-in-a-stub`), and could change it there.
  Refactorings that move a definition, remove it, or change its parameters do not look at stubs, and leave them out of date without a warning.
- Bug: Convert to Instance Method crashes before Python 3.12 when the function has a line with only a backslash at its start, which `tokenize` does not read there (`_names_spelled_in`).
- Change Comment and Remove Comment: answer the [hazards](docs/hazards.md), and run an [adversarial pass](docs/adversarial-pass.md) by another model than the one that wrote them.
  The random programs of the corpus don't try them.
