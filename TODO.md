# To do

## Open decisions

- Whether to keep assuming that a name computed at run time does not reach a module global through a module object (see [limitations](docs/limitations.md#module-objects-from-strings)).
- Decide whether to refuse names that frameworks other than unittest and pytest look up in a module, which the eleventh adversarial pass found accepted: `setup`, `teardown`, `setUp`, `tearDown`, `setup_package`, `additional_tests`, `load_ipython_extension`, `unload_ipython_extension`, `includeme`, `upgrade`, `downgrade`, `register`, `unregister`, `plugin_loaded`, `classFactory`, `build_wheel`, `get_requires_for_build_wheel`, `load_configuration`, `plugin`, `application`, and `create_app` (see [references outside the program](docs/limitations.md#references-outside-the-program)).

## Remaining work

- Performance benchmark (`perf/`): add the 100k project.
  Rename refuses a module-level name that many files use in every project of 15,000 lines or more that was tried, with up to 40 candidate names each (prompt_toolkit, pip, sqlfluff, LibCST, rich, black, jedi, scrapy, werkzeug, urllib3, click, starlette, isort and others).
  The reasons: `dynamic-access-possible` for `from m import *`, `inspect.getmembers`, `exec` and `getattr` anywhere in the workspace, even when only a test uses it; `binding-would-change` for a class body that looks the name up when the metaclass is not known, and for the builtin check; `runtime-protocol-name` for pytest.
  A workspace of one source directory avoids the tests, but then the absolute imports of the package no longer resolve, so only the file with the name is edited.
  Pendulum (12,333 lines in `src/`) is the only project of 10,000 lines or more where a class used in several files passes; it is the 10k project.
- Refusals that are not needed, found by an adversarial pass:
  - Extract Method refuses every extraction in a module with a `lazy import`.
  - Extract Method refuses an expression after a character outside the Basic Multilingual Plane on its line, such as `print("😀", x + 1)` or a non-BMP identifier, though it accepts one after `é` or CJK text.
  - Extract Method takes `class _:` for a class that mangles private names, an async generator expression for `await`, a class wholly inside the selection whose method calls `super()` for a class cell, and `global G` with its assignment wholly inside the selection for a write of a global; it refuses a `_helper` name beside `class K: __all__ = [...]`, and a nested `def` that captures a parameter that never changes (`declaration-escapes`) where the lambda form is accepted.
  - One file of the workspace that does not parse, such as a Python 2 script, stops every refactoring.
  - Every refactoring that adds or renames a module-level name refuses every name of a module where any file of the workspace mentions `__path__`, as a plugin loader that runs `pkgutil.iter_modules(pkg.__path__)` does, and a name that a data file of the package's directory starts with, such as `rates.txt`.
    Telling code that only reads `__path__` from code that changes it, and importable entries from data files, would allow them.
  - Extract Method refuses, after the first write in a `try`, copies that cannot fail but are not constants or local variables, such as `y = -1`, `y = {}`, `y = f"x"`, `y = a is b`, or a builtin; it takes a name in a local annotation (`x: later = 1`), which is never evaluated, and a variable assigned under `if 1:` or before `break` in `while True:` for possibly unbound; and it refuses every expression in an f-string field, statements after `;` or on the line of `if a:`, and a type alias statement in the selection.
    A nested `def` or class whose annotations mention a local that does not change is extracted; it is refused (`declaration-escapes`) only when the rest of the function uses it, which is needed, since its `__qualname__` would name the new function.
  - Extract Method and Extract Non-capturing Lambda / IIFE refuse statements with a `return` that end the body of an `if` or `else` that ends the function, and a variable that only unreachable code reads, which could be passed.
  - Extract Non-capturing Lambda / IIFE refuses statements at module level that assign `__version__` or `__author__`, as it does for every dunder name, and names that a class body with a third-party base class reads.
  - Extract Non-capturing Lambda / IIFE takes a list or object that the program makes for one that may hold anything once a function outside the workspace gets it, such as `monkeypatch.setitem` or `weakref.ref`, and so returns it or refuses.
  - Move Static Member and Rename of `self.name` refuse an object that is only passed through a library, as in `Thread(target=run, args=(order,))` and `executor.submit(run, order)`.
    They follow attributes by name alone, so an attribute of the same name on another object counts too.
  - Rename refuses `f"{order['total']=}"`, because it does not copy quotes into the literal part of the f-string.
  - Move Static Member refuses a static method that uses an imported module, even when the target module imports it too.
  - Move Static Member to another module needs `allowImportChanges` for every `@staticmethod`, because a decorated definition counts as code that runs at import.
  - Move Static Member refuses a member that shares its line with another.
  - Rename warns about, and for attributes refuses, any string literal that equals the name, also where nothing looks a name up with it.
  - Move Static Member refuses when `type` is used anywhere in the workspace, and when another class body binds the member's name.
  - Rename refuses attributes other than `self.name` of a closed class, and every `__private` name.
  - Extract Non-capturing Lambda / IIFE takes a local type alias for possibly unbound, and refuses assignments in the body of a `with` statement over a plain lock, such as two statements in `with lock:`; only a call of the builtin `open` is known not to suppress an exception.
  - Extract Non-capturing Lambda / IIFE refuses to assign a variable of the function again when a type alias or the body of a generic class uses it, even when that cannot run during the selection.
  - Split And-Condition, Join Nested Ifs, Consolidate Duplicate Conditional Fragments, and Move Statement into Branches refuse code with a template string or an f-string `=` field whose expression spans lines, as the specification asks, although lines inside a string are never re-indented, so the recorded text would stay the same.
  - Move Statement into Branches refuses a branch on its header's line that would get no copy (`if a: return None`), as the specification asks, although it does not change.
- Extract Variable refuses a new name that the function already uses (`name-already-used`), so it cannot give each branch the same `cost = ...; res["cost"] = cost` that Consolidate Duplicate Conditional Fragments needs; the `lift-pass-cost` kata starts after that step.
  Allowing it where reusing the name provably cannot change what any read of it sees (such as an `UnboundLocalError` or an earlier value) would close the chain.
- Prerelease versions become `-ci.N` instead of `-main.N` (npm packages, tags, and update checks); switch right after a version bump, because `-ci.9` sorts before `-main.8` of the same version.
- The weekly Older Python Versions workflow fails on the copy for 3.5 and 3.6: 10 tests expect success where these versions are refused (`truth-test-count-changes` for Split And-Condition and Join Nested Ifs, no `dataclasses` for Extract Object from Arguments). Give those tests the refusal as their expectation on these versions.
- A batch result has no `commit` message, which the specification asks of batch mode and of the MCP tool `batch`.
- Refuse Make Method Static, and the other refactorings that need a closed class, where `runpy` gives the class: `runpy.run_module("lib")["Order"]` can be subclassed, and the subclass is not seen.
- An import by a name that means nothing from the root, such as `from shop import Order` for `backend/shop.py`, is refused wherever a refactoring would have to change it.
  Where only one file can have the name, and it is not the name of an installed module, the import could be followed and changed.
- Replace Duplicate Function keeps only a function of the same file (`keep` in another file is refused).
- `visible-outside-workspace` does not follow a star import that makes a private module's name public.
- Make the tool standalone (see [principles](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/correctness-and-refusal-principles.md#standalone)): ship a self-contained binary or a zipapp with an embedded interpreter.
- Refuse cleanly when the repo uses a language version the bundled analyzer cannot parse, and when the repo's build tool is missing but needed.
- Reorder Parameters refuses methods and `__init__`; the checks of Extract Object from Arguments for closed classes could allow some.
  The first adversarial pass, by Claude Sonnet, found three gaps, now closed; repeat it until it finds nothing.
  It ran the results only on Python 3.15, and did not try stubs, `atexit`, `signal`, or pytest plugins.
- Reorder Parameters refused all 419 places tried in toolz, idna, humanize, boltons and more-itertools on 2026-12-23, so it is of little use on real projects yet.
  Nearly every refusal is for one use of `import *`, `exec`, `compile`, `sys.modules`, `import_module` or `__import__` somewhere in the project, often in a test or in another module, which blocks nearly every module-level function.
  Other refactorings that must find every call share this.
- Next: follow `from m import *` when `m` is certainly a module of the workspace, instead of refusing every function of `m` (`calls-not-traced` or `dynamic-access-possible`).
  It blocked about 130 of the 300 or so functions tried in the five projects above: nearly all of more-itertools, and most of toolz, whose `__init__.py` files re-export their modules this way.
  The names are those of a literal `__all__` that nothing else changes, or else the public globals of `m`; keep refusing when either can't be proven, such as a computed `__all__`, a module `__getattr__`, or a later binding that may hide a name.
  Measure the five projects again afterwards, since a function can also be refused for another reason.
- Reorder Parameters refuses a function when unrelated code reads `__traceback__`, or calls `vars(args)` on an object that is not a module.
- Update stub files (`.pyi`): Rename refuses a name that one may declare (`name-in-a-stub`), and could change it there.
  Refactorings that move a definition, remove it, or change its parameters do not look at stubs, and leave them out of date without a warning.
