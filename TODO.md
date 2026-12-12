# To do

## Open decisions

- Whether to keep assuming that a name computed at run time does not reach a module global through a module object (see [limitations](docs/limitations.md#module-objects-from-strings)).

## Remaining work

- Performance benchmark (`perf/`): add the 10k and 100k projects.
  Rename refuses every module-level name that more than one file uses, in every project tried: `from m import *` and `.f_locals` (ApprovalTests.Python), a class body that looks the name up when the metaclass is not known (pygments, pytest), `runtime-protocol-name` where the workspace uses pytest (ApprovalTests.Python, pytest), and the builtin check (toolz, pytest).
  Only locals and per-module `setup` functions succeed, and they touch one file.
  Candidates for 10k and 100k are boltons (14,855 lines in `boltons/`) and sphinx (74,609 lines in `sphinx/`, about 33 s per rename); each needs a symbol that Rename accepts.
- Refusals that are not needed, found by an adversarial pass:
  - Extract Non-capturing Lambda / IIFE reports `internal-verification-failed` for a keyword argument of a local function, for two lambdas with equal parameters on one line, and for a package passed as a parameter, where `pkg.name` no longer resolves.
  - Extract Non-capturing Lambda / IIFE refuses statements at module level that assign `__version__` or `__author__`, as it does for every dunder name, and names that a class body with a third-party base class reads.
  - Extract Non-capturing Lambda / IIFE refuses (`resource-freed-earlier`) the body of a loop that assigns the result of a function outside the workspace and then does more, because nothing shows that the result does nothing when it is freed.
  - Extract Non-capturing Lambda / IIFE takes a list or object that the program makes for one that may hold anything once a function outside the workspace gets it, such as `monkeypatch.setitem` or `weakref.ref`, and so returns it or refuses.
  - Move static member and Rename of `self.name` refuse an object that is only passed through a library, as in `Thread(target=run, args=(order,))` and `executor.submit(run, order)`.
    They follow attributes by name alone, so an attribute of the same name on another object counts too.
  - Rename refuses `f"{order['total']=}"`, because it does not copy quotes into the literal part of the f-string.
  - Move static member refuses a static method that uses an imported module, even when the target module imports it too.
  - Move static member to another module needs `allowImportChanges` for every `@staticmethod`, because a decorated definition counts as code that runs at import.
  - Move static member refuses a member that shares its line with another.
  - Rename warns about, and for attributes refuses, any string literal that equals the name, also where nothing looks a name up with it.
  - Move static member refuses when `type` is used anywhere in the workspace, and when another class body binds the member's name.
  - Move static member reports `internal-verification-failed` when the target class body reads a global with the member's name.
  - Rename refuses attributes other than `self.name` of a closed class, and every `__private` name.
  - Extract Non-capturing Lambda / IIFE takes a local type alias for possibly unbound, and refuses assignments in the body of a `with` statement over a plain lock, such as two statements in `with lock:`.
  - Extract Non-capturing Lambda / IIFE refuses to assign a variable of the function again when a type alias or the body of a generic class uses it, even when that cannot run during the selection.
- Unroll loop reports `internal-verification-failed` when re-indenting would change an expression split across lines inside a template string or a self-documenting f-string; it should refuse with a precondition.
  Pull request #30 covers only the lines of triple-quoted template strings; pull request #29 adds `check_reindented_copy_means_the_same`, which could be shared.
- Specification pull request #34 does not mention that Move statement into branches and Consolidate duplicate conditional fragments refuse when re-indenting would change a statement, or that Move statement into branches refuses before a later `global` or `nonlocal`.
- Make the tool standalone (see [principles](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/principles.md#standalone)): ship a self-contained binary or a zipapp with an embedded interpreter.
- Refuse cleanly when the repo uses a language version the bundled analyzer cannot parse, and when the repo's build tool is missing but needed.
