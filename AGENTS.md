This repo implements the Python side of RiktigRefactor.
The specification is the source of truth: <https://github.com/RiktigRefactor/riktigrefactor.spec>
Read its `README.md`, `correctness-and-refusal-principles.md`, and the page for the refactoring you are changing before you change behavior.
Soundness comes before completeness: refusing is always acceptable, and wrong output never is.
A refactoring gets its ✅ only by the steps in [hardening.md](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hardening.md).

When asked to "build" or "test", run `./build-and-test`.
Also run it automatically before each commit.
Run `mise run quick-check` before every push: it takes seconds, and finds wrong types and what does not import with the newest Python, 3.7, or 3.5.
Run `./run ARGS` to build the command line from source and run it with those arguments, in the current directory.
For a quick run while working, pass a filter to `./build-and-test`, which hands it to pytest: `./build-and-test -q -k "extract_method or extract-method"` runs the tests whose names contain either spelling: unit tests use underscores, and case tests use the hyphenated names of their directories (about 20 seconds instead of 4 minutes on 2 cores).

## Architecture

The semantic engine is the Python standard library only: `ast` for syntax and positions, and our own scope analysis in `src/riktigrefactor/semantics.py`, cross-checked against CPython's `symtable`.
There are no third-party run-time dependencies; pytest, pytest-xdist, ApprovalTests, and mypy are the only dev dependencies.
Test dependencies have no versions, on purpose (see [UPDATING_DEPENDENCIES.md](UPDATING_DEPENDENCIES.md#test-dependencies)); do not pin them.
Edits are text-span replacements computed from `ast` positions, so trivia outside the edits is preserved exactly.

- `protocol.py`: request and result types, `RefusalError`, and the shared refusal codes.
- `workspace.py`: loading a project root, module names, and offset/position conversion (`ast` columns are UTF-8 bytes; protocol columns are Unicode scalar values).
- `source_files.py`: which files are source, links to directories, and whether `src` is a package.
- `enclosing_project.py`: whether a workspace is only a part of a project, which is a mistake in the request.
- `python_version.py`: which version of Python a workspace is checked against, from the option, a setting, or an exact version in the project's files (`version_specifiers.py` reads specifiers, `toml_values.py` TOML without `tomllib`, and `setup_script.py` finds the call of `setup` in a `setup.py`); `other_python.py` finds that Python and runs the tool with it.
  Only the command line and the MCP server choose a version; the library and most tests check against the running Python.
  A test of what users get has the marker `projects_name_their_python`, or a `riktig.toml` when it starts a process.
- `target_python.py`: `Target`, the Python that a workspace is checked against, which `Workspace.target` holds: whether a text compiles, its scopes and code, what this version does differently, and what its standard library and builtins have.
  Its answers are plain data, so that a process of another Python can give them later; for now the running Python does.
  Never compare `sys.version_info`, call `compile` or `symtable`, or read `builtins` or a module of the standard library elsewhere to learn about the checked code; only what this code itself needs, such as the shape of `ast` nodes, may ask the running Python.
- `standard_object.py`: how `Target` describes a class, module, or other object of the standard library; two descriptions are equal exactly when the objects are the same.
  Ask `Target` a question with a name of its own about one, such as `is_subclass` or `mro_of`, and never handle the live object.
  `library_of_the_running_python.py` answers these questions; only `Target` uses it, and it knows nothing of the workspace.
  `tests/test_standard_objects.py` compares the answers with the live objects of the whole standard library.
- `semantics.py`: the binding model; every name occurrence and the symbol it binds to.
  See [docs/semantic-model.md](docs/semantic-model.md).
- `standard_modules.py`: the modules that Python finds before any file, so a workspace file with such a name is not what an import means.
- `name_meanings.py`: the one place that decides what a name or dotted path certainly is, and what it can be; `names_set_by_spelling.py` finds code that sets globals by their spelling.
  Never follow an import or a path to a module, function, or class in any other way.
  Ask `uses_of` there for every use of a function of Python that makes a change unsafe, such as `getattr`, never for its spelling; [docs/semantic-model.md](docs/semantic-model.md#uses-of-a-function-of-python) says which question needs which call.
- `uses_of_paths.py`: how `uses_of` finds them; `suspect_calls.py`: whether particular code, such as the body of a function, may call one, also through a variable.
- `selection_pattern.py`: checking a location against its `selectionPattern`; `SKILL.md`: what `riktig-py skill` prints.
- `verification.py`: re-parse, compile, and the re-binding check that every refactoring runs before returning edits.
- `definite_assignment.py`: which variables of a scope are certainly assigned at each point; the two extractions of statements and Inline Function ask it.
- `moved_code.py`: comparing code that a refactoring wrapped or moved with the original, in order and name by name.
- `extract_iife_allow_list.py`, `rename_allow_list.py`, `move_static_member_allow_list.py`: the syntax each refactoring accepts, with reasons; everything else is refused.
  A new Python version's syntax goes here only after a reason is found.
- `docs/hazards.md` answers every hazard of the specification for the refactorings that are not experimental, except Extract Method, which answers them in its own table in `docs/extract-method.md`.
- `dynamic_access.py`: finding code that may use a name by its spelling; `names_in_strings.py`: paths and code in strings, and scripts without a suffix; `names_of_test_frameworks.py`: names that unittest looks up, which are refused, and those that pytest looks up, which have a warning.
- `visible_outside.py`: the warning `visible-outside-workspace`; every refactoring that renames, removes, moves, or re-signs a declaration reports it.
- `members_with_a_role.py`: the one place that decides whether something uses a global or a method because of its name.
  Every refactoring that adds, deletes, moves, or re-signs one asks it, or refuses such names in its own check.
- `class_namespaces.py`: whether a class body looks names up in a plain dict, or a metaclass may answer them.
- `module_window.py`: which code may use a name before the statement that defines it.
- `import_roots.py`: which files an import can mean when Python does not import from the root, as in a script next to the file; `name_meanings.py` asks it about every import, so whoever asks what a name can be, or for every use of a symbol, sees those files too.
- `imported_files.py`: which files of the workspace running a file imports.
- `implicit_submodules.py`: submodules that importing a standard module loads in another package (derived by a test).
- `imports_of_another_file.py`: imports that mean another file of the workspace when a script runs from its own directory, or after a change to the import path.
- `import_path_changes.py`: code and files that change `sys.path`, and which other files a module name may then mean.
- `objects_given_to_libraries.py`: whether the program visibly gives a class, or an object of it, to code outside the workspace.
- `names_in_build_files.py`: the words of `pyproject.toml`, `setup.cfg`, `setup.py`, `tox.ini`, and the files that `setup.cfg` reads, which may name a module and an object in it.
- `strings_as_types.py`: strings that are evaluated by name as types, such as string annotations.
- `spelled_names.py`: whether anything in the workspace spells a name; `star_imports.py`: where a star import takes a global; `dunder_all.py`: the one place that decides whether anything but the statements of a module may set its `__all__`; `function_uses.py`: uses of a function that cannot call it; `literals.py`: literals of immutable types.
- `names_given_to_factories.py`: names that an object gets as a string, by which pickle finds it.
- `callers_module.py`: the functions of Python that ask which module calls them, such as `namedtuple`; every refactoring that moves code to another function or module asks it.
- `listed_files.py`: code that lists files or modules, which finds a file that a refactoring adds.
- [docs/effects.md](docs/effects.md): what a refactoring does to a program (a name is bound later, code runs in another function, a class gets a name, a file is added), and the one checker of each effect.
  Fix a behavior change in the checker of its effect, for every refactoring that has the effect, and not in the refactoring that showed it; `tests/test_effects_are_checked.py` holds the table.
- `own_scope.py`: the code that a function runs itself, which includes the headers of the functions and classes in it.
- `context_managers.py`: which `with` statements certainly let every exception go on.
- `plain_values.py`: expressions that certainly give a value of an immutable builtin type, whose end nothing can see, and variables that hold only these; the two extractions leave such a variable out when it is unread, and Remove Unused Returned Value removes one.
- `names_in_stubs.py`: stub files (`.pyi`), which may declare a name that Rename would change.
- `outside_callers.py`: whether code outside the workspace, or a protocol of Python such as `__getnewargs_ex__` or a class created by `type(...)`, may call a function or method, and so pass its parameters by keyword.
- `names_looked_up.py`: the names that Python and the standard library look up on objects that they get.
  `tests/test_names_looked_up.py` derives them from the running Python; when a new version makes it fail, run it with `RIKTIG_WRITE_EXPECTED=1` and read the difference.
  Never trust a library call that the tests do not derive.
- `names_checked_by_types.py`: whether `isinstance`, a class pattern, or a mapping pattern of the workspace may look for a member by name.
- `module_attributes.py`: which attributes of a module object reach its namespace, derived from the running Python; only `Target` asks it.
- `frames_of_python.py`: what of Python can give a frame, a traceback, or the cells of a closure (derived by `tests/derived_frames.py`).
- `names_set_from_outside.py`: whether a global is always bound when it is read, and what else may set it or a builtin; every refactoring that moves code to another module, or adds a global, asks it.
- `source_statements.py`: where statements are in source text.
- `matching_nodes.py`: the node at the same place in a copy of a syntax tree, or in the new tree, with the type of the old one; every check of the expected tree finds its nodes with it.
- `field_annotations.py`: whether a parameter's annotation can become the annotation of a dataclass field.
- `annotation_writing.py`: what Add Type Annotation shares with Change Type Annotation.
- `type_checking_constant.py`: what is certainly `typing.TYPE_CHECKING`, and what may set it.
- `adding_imports.py`: what adding an import statement at the top of a file needs: whether its name is new, and where it goes.
- `type_imports.py`: the imports that a new type needs, under `if TYPE_CHECKING:`, and whether adding that can be seen, for the option `typeImports` of both.
- `overridden_members.py`: whether a method certainly overrides one of a base class, by what the source says, and not by what the program could do to it; `override_markers.py`: what is certainly a marker such as `typing.override`; `override_marker_import.py`: which import of one the tool may add, for Add Override Marker; `agreed_marker.py`: the import that all other files have, and how one more file can write it; `marker_modules.py`: whether a module of the project only defines a marker; `modules_loaded_with_typing.py`: the modules of Python that an import of `typing` or `typing_extensions` loads (derived by a test).
- `declared_dependencies.py`: whether a project declares that it always has a package, and not whether one is installed.
- `compared_strings.py`: strings that are only compared, and not used to look something up.
- `annotation_readers.py`: what may read the annotations of a function at run time, for Add Type Annotation and Change Type Annotation.
- `independent_expressions.py`: whether two expressions can be evaluated in either order, and `reordered_lists.py`: arguments or parameters written in another order with their comments, both for Reorder Parameters.
- `truth_tests.py`: where CPython tests a condition such as `a and b` by jumping, so that moving it changes how often an operand is tested for truth.
- `refactorings.py`: the list of every refactoring, which the command line, batch mode, the tests, and the fuzzer read.
  Each refactoring is in the module of its name, such as `rename.py` or `extract_iife.py`, which ends with its `DESCRIPTOR` (see `refactoring_descriptor.py`).
  `instance_attributes.py` holds Rename of `self.name`, `method_names.py` Rename of a method with `class_families.py` (which classes are related, what an object certainly is, and which mentions keep a class to themselves), `names_of_standard_bases.py` (the names that base classes of the standard library have or look up, derived by a test), `type_hints.py` (what annotations say an object is, for the option `trustTypeHints` only, since that is no proof) and `reflection.py` (the names, modules, and uses of `type` that are known to be harmless) with `modules_without_reflection.py` (modules of the standard library whose source was read for that, with reasons), `local_variables.py` serves Remove Dead Assignment, `module_import_effects.py` (which modules import without effects) serves Remove Unused Import, `closed_classes.py` (classes whose instances the whole workspace shows) serves Convert to Instance Method, and `new_local_name.py` (checks of a new local's name) serves Extract Variable and Split Variable.
- `all_occurrences.py`: finds every occurrence of an expression for `allOccurrences`, which replaces all of them or refuses; `extract_iife_every_occurrence.py`: the lambda that all of them call.
- `attribute_reads.py`: what a function visibly does to the attributes that an expression such as `item.name` reads.
- `possible_changes.py`: whether code between two occurrences of an expression is known to change nothing that the expression reads.
- `reindentation.py`: re-indenting the lines of statements, or refusing where that could change them, and those of an expression that moves.
- `parentheses.py`: where an expression that takes the place of another one plainly needs no parentheses, for Inline Variable and Inline Function.
- `names_shared_with_caller.py`: when a local of an inlined function can share a variable of the caller, for Inline Function.
- `if_headers.py`: the text of `if` and `elif` headers and their bodies, for Split And-Condition, Join Nested Ifs, Collapse Else-If, and Expand Else-If.
- `if_chains.py`: the branches of an `if`/`elif`/`else` chain, and what may move into or out of them, for Consolidate Duplicate Conditional Fragments and Move Statement into Branches (Chain Exclusive Ifs uses `is_elif`).
- `conditions_on_locals.py`: conditions that run no code and cannot raise, and what one says about another, for Introduce Empty Conditional, Remove Empty Conditional, and Replace Condition with Known Value; `changes_of_flags.py`: what may assign an attribute that is assumed to be a flag; `tested_locals.py`: what these share with Chain Exclusive Ifs; `selected_expression.py`: the expression that a range selects.
- `dropped_code.py`: whether code that goes away, although it never ran or did nothing, decided how the rest compiles; `partly_constant_conditions.py`: taking literals out of `and`, `or`, and `not`, for Simplify Constant Condition.
- `whole_comments.py`: which comments are one whole comment; `comments_that_tools_read.py`: those that Python or another tool reads; `comment_edits.py`: the proof that an edit changes only a comment, for Change Comment and Remove Comment.
- `batch.py`: batch mode, which runs refactorings together; `batch_switch.py`: the one switch that turns it off for users, for now.
  Tests of it call `run_actions_together`, and tests of the command or the MCP tool use the fixture `batch_switched_on`; do not mention it in the docs for users.
- `mcp_server.py`: the protocol of `riktig-py mcp`, written without the MCP SDK (see [docs/mcp.md](docs/mcp.md)); `mcp_tools.py`: its tools, which read requests as batch mode does; `tool_descriptions.py`: what they say and which options they take.
- `explanations.py`: every refusal and warning code, for `explain-refusal`.
- `warning_kinds.py`: what each warning says about breaking something, which decides the commit message's prefix and body.
- `cli.py`: the `riktig-py` command; `markers.py`: test selection markers; `diff.py`: unified diffs.

Decisions already made:

- Rename covers names (locals, parameters, functions, classes, and module globals, including imports across workspace modules) methods whose every use is proven to be on their family of classes, and instance attributes reached only as `self.name` in a closed class.
  With `trustTypeHints`, type hints say what the other objects are, with a warning at each hint.
  Other attributes and fields are refused with a code, and this is documented in [docs/limitations.md](docs/limitations.md).
- Extract Non-capturing Lambda / IIFE generates a lambda or nested function that captures nothing from enclosing function scopes: every local it reads is a parameter, and every local it writes that is read afterwards is returned and assigned back.
  Module globals and builtins are looked up by name, unless a local shadows them.
  The generated function must have no free variables (verify with `symtable`).
- The target is the latest Python (3.15 now); the code must work on 3.7 and later, and a copy that `npm/older_python.py` makes must work on 3.5 and 3.6.
- A change is checked against one version of Python, which the user names unless the project requires exactly one; several versions are not checked, and the docs say so.
- The PyPI package is `riktigrefactor`, the import is `riktigrefactor`, and the command is `riktig-py`.

## Test cases

Cases are directories under `tests/cases/<refactoring>/<group>/<case>/`, in the [specification's test format](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/test-case-format.md).
Each holds a `case.json`, an `input/` directory, and an `expected/` directory unless a refusal is expected.
The program's entry point is `main.py`; every input and expected file set is a complete program that raises (an `assert`) if its behavior is wrong.
The selection is found by `selectionPattern` in `case.json`, or marked with a trailing comment: `# [text]` (or `# [text]#2` for the second occurrence), `# |name` for a cursor, or whole lines between `# [` and `# ]` lines.
To create the `expected/` directory for a new case, run the tests once with `RIKTIG_WRITE_EXPECTED=1`, then read the output and confirm it is correct and behavior-preserving before keeping it.
Edge cases set `"naiveShouldFail": true`, so the tests prove the assertion can detect the problem; the naive implementations are in `tests/naive.py`.
Cases cite the Language Reference in their `spec` field; see [docs/building-and-testing.md](docs/building-and-testing.md).

## Secrets

Always obscure API keys and other secrets, especially in saved screenshots.

## Python

The most important thing about a name is that it not be misleading.
A reader should never need to look at how a variable or function is used or implemented to understand what it represents.
It is OK to make the name long to achieve this.
If you see a comment explaining what a function or variable does or is, rename it to make it more obvious.

Avoid the conditional expression (`x if c else y`) except for very simple cases.
See the `python` skill for pitfalls with `ast` positions and scopes.

## Committing

Before committing, run `./build-and-test`.
If the change has more than one thing going on, split it into multiple commits, each with a clear purpose.
Especially separate refactoring from behavior changes.
See [CONTRIBUTING.md](CONTRIBUTING.md) for the commit notation convention.

## Cloud sessions

- `gh pr create` is blocked in cloud sessions (it uses GraphQL).
  Open pull requests with `gh api repos/OWNER/REPO/pulls -f title=... -f head=... -f base=main -f body=...`.
- Cloud sessions reach the network only through an allowlisting proxy.
  Hosts needed: PyPI (`pypi.org`, `files.pythonhosted.org`), and conda-forge (`conda.anaconda.org`) for `quick-check`.
- Where there is no `mise`, get it with `npm install -g @jdxcode/mise`.

## Memory

Never use Claude Code's persistent memory system for this project.
Durable guidance (conventions, process corrections, preferences) belongs in-repo instead — this file or a skill — so it's visible in version control and to every contributor, not just stored privately for one user.

## Decisions

When you need input on a decision:

- First, pick the option you think is best and propose it. Start that message with `⭐ 1:`
- Also list the alternatives you rejected, each with a brief reason why. Start each with `❌ n:`

Then have a discussion.
This formatting applies every time you present a decision, even a quick one — don't let a short or informal-feeling exchange skip it.

## To-do list

The [cross-repo to-do list](https://github.com/RiktigRefactor/RiktigRefactor.Spec/blob/main/TODO.md) in the Spec repo holds open decisions and remaining work across all repos.
Update it as items are decided or done, and delete what is done.
[TODO.md](TODO.md) holds this repo's remaining work.
Don't use the claude.ai project's to-do doc.

- Think before coding. State assumptions, surface tradeoffs, push back when warranted.
- Simplicity first. Minimum code that solves the problem. Nothing speculative.
- Surgical changes. Touch only what you must. Clean up only your own mess.
- Goal-driven execution. Define success criteria. Loop until verified.
