# Refusals and limitations

Each refusal has a code, listed in [refusal-codes.md](../refusal-codes.md).

See [limitations](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/limitations.md) for what is out of scope, such as reflection, serialization by name, and updating comments and strings.

## One version of Python

Riktig checks a change against one version of Python, which the project or the caller [names](command-line.md#the-python-version).
If a project targets several versions, Riktig does **not** ensure that the changes are valid on all of them.
For example, checked against Python 3.15:

- Inline Function can give `for word in "<", *words:`, and Extract Non-capturing Lambda / IIFE can give the decorator `@(lambda: loud)()`; both are syntax errors before Python 3.9.
- `inlineAll` deletes a `def` whose annotations call a function, which Python runs before 3.14.

Choose the lowest version that the project supports, and run the tests on the others: that a change is valid on the lowest does not prove that it is on a later one.

## What a program can observe about itself

These are not behavior for any refactoring, and are neither refused nor warned about unless another section says so.
They follow the specification's [limitations](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/limitations.md).

- [Reflection](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/limitations.md#reflection-and-dynamic-access): `dir`, `inspect.getmembers`, `vars(obj)`, and `__dict__` list members that moved or have another name, and `__name__`, `__qualname__`, `__module__`, `__annotations__`, and `inspect.signature` show the new names.
  A class's `__static_attributes__` lists the attributes that functions in its body assign through a name `self`; Extract Method moves `self.b = v` from a method into a module-level function, so `b` leaves the list.
  Some uses of these are refused, because they could also reach a value by its name.
- [Line numbers and frames](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/limitations.md#line-numbers-change): tracebacks, `inspect.stack()`, `warnings` (`stacklevel`, and the registry that shows a warning once per line), and `logging` (`stacklevel`, `funcName`, `lineno`).
  Extract Non-capturing Lambda / IIFE adds a frame, so `warnings.warn(..., stacklevel=2)` in the selection names another line.
- Weak references to objects of workspace classes and of other packages: a `weakref.ref` callback or `weakref.finalize` can run earlier or later, and a weak reference can be dead earlier.
- When an object is freed, which the Python language reference does not promise (garbage collection timing).
  Extract Non-capturing Lambda / IIFE can move it to the end of the extracted call: `__del__` of an object, the flush and close of a file that is not closed, and the `finally` of a generator that is not finished then run when the call returns, instead of when the original assigned the variable again or deleted it, or the caller's handling of an exception that leaves the call.
  Extract Non-capturing Lambda / IIFE [returns](extract-iife.md#objects-that-clean-up-when-they-are-freed) every variable that the selection assigns and that may hold more than plain values, such as strings and numbers, so what it holds lives at least as long as before, except where a variable cannot be returned.
  Cleanup at a fixed point in the code, such as a `with` statement or an explicit `close()`, is preserved.
- Which globals a finalizer (`__del__`) still finds while Python exits.
  Python can then set the globals of a module to `None`, first those whose names start with one underscore, then the others in the order they were first assigned.
  A function that Extract Method makes from code that `__del__` runs can be gone by then, so the call fails (`'NoneType' object is not callable`), which Python prints and ignores.
  Extract Non-capturing Lambda / IIFE adds no global, so it does not have this problem.
  Rename that adds or removes the underscore, and Move Static Member to a class with another place or underscore, change what is left in the same way.
- Names in error messages, such as the variable in the text of a `NameError` or `UnboundLocalError`, or the parameter in the `TypeError` for a missing argument.
- Dispatch on the name of a class or function, as in `getattr(self, "visit_" + type(node).__name__)`, which `ast.NodeVisitor` also does: renaming the class `Add` makes it look for `visit_` and the new name.
- The order of `locals()` in a function, which is that of the first mention of each variable in the code: Consolidate Duplicate Conditional Fragments and Move Statement into Branches can change it.
- Whether two equal constants are one object (`is`, `id`), which Python does not promise.
- Warnings of the compiler, such as `SyntaxWarning: "is" with 'int' literal`, `'str' object is not callable; perhaps you missed a comma?`, or `assertion is always true`: a refactoring can remove one, as Extract Method, Extract Variable, Extract Constant, and Extract Non-capturing Lambda / IIFE do when the literal becomes a call or a name, or add one, as Inline Variable and Inline Function can when they put a literal there.
  A program that turns warnings into errors (`python -W error`, `warnings.simplefilter("error")` before an import) then fails to compile where it did not, or compiles where it did not.
- Names that are computed at run time, and code in strings, except where Rename and Move Static Member [detect it](rename.md#names-in-strings).
- A library that looks for an attribute by name on an object of the workspace, where the object reaches it by a path that Rename and Move Static Member [do not follow](move-static-member.md#objects-that-a-library-gets).
  Examples are an object that is registered under a computed name, that an attribute hook or `__iter__` gives, that a library finds through a module or `gc`, or that code outside the workspace fetches by itself.
- Files that are not Python source in the workspace: templates, data files of the application, notebooks, stubs, compiled modules, saved data such as pickles, and code that imports the workspace.
  An application that reads a module or attribute name from its own data files (any `.json`, `.yaml`, `.toml`, `.ini`, `.txt`, `.csv`, or README that is not one of the files below) looks the name up at run time, like `getattr` with a computed name, and the tool does not see it.
  The files that Python, its standard library, and the packaging standards resolve names from are read as text:
  - the `[project.scripts]`, `[project.gui-scripts]`, and `[project.entry-points]` tables of `pyproject.toml`, those of Poetry (`[tool.poetry.scripts]` and `[tool.poetry.plugins]`), and `[options.entry_points]` of `setup.cfg`;
  - `entry_points.txt` anywhere in the workspace, also in `*.egg-info` and `*.dist-info`;
  - every `.ini`, `.cfg`, and `.conf` file that `logging.config.fileConfig` could read (one that parses with `configparser` and has a `loggers`, `handlers`, or `formatters` section), and every `.json`, `.yaml`, `.yml`, and `.toml` file that has the words `version` and one of `handlers`, `formatters`, `filters`, `loggers`, or `root`, as `logging.config.dictConfig` needs.
  Directories that start with a dot, such as `.github`, are not read.
  A file of these kinds that is there but cannot be read stops the tool with an error, as an unreadable source file does.
  Rename and Move Static Member refuse a name when one of these files has it as a word and also the first part of the name of its module, in any syntax.
  A reference in any other file is not seen.
- A library that calls a function of the workspace with keyword arguments of its own, where the function reaches the library by a path that Rename does not follow, such as a container, a return value, or an object that the library looks into: renaming the parameter breaks it.
  Where the program [visibly gives it](rename.md#parameters-and-keyword-arguments), or the function overrides a method of a library's class, the rename is refused.
- With Python 3.6, how often the operands of `and` and `or` in a condition are tested for truth: an optimization of the bytecode applies only where the code around it is short enough, so any change of the length of a function can change it for an unrelated condition, which only a `__bool__` or `__len__` with an effect sees.
  With Python 3.5 the same happens only in code of 64 KB or more.

## Visible outside the workspace

The workspace is taken for the whole program, so callers outside it are not updated.
A refactoring that renames, removes, or moves something that code outside the workspace could use, or changes its signature, reports the warning `visible-outside-workspace`; it never refuses for that.
Code outside could use what a module's `__all__` lists, and what has no name on its path (package, module, class, own name) that starts with an underscore, other than a dunder name, also through a public module that imports it from a private one.
A parameter counts like its function, unless it can only be passed by position.
Variables of a function, and what a function defines, never count.
A star import that makes a private module's name public is not followed.

## Comments that are lost

A refactoring never refuses because it would lose a comment or a docstring: it drops it, and reports the warning `comment-lost` where it was.
A comment that moves with its code gives no warning.
Change Comment and Remove Comment give no such warning for the comment that they change or delete.
Make Method Static still refuses a call with a comment or line break between `self` and the name of the method (`call-not-convertible`).

## References outside the program

References from outside the program are not checked or changed, such as developer scripts in any language (shell, PowerShell, batch, makefiles, Dockerfiles), CI workflows, the configuration of tools that are not part of Python or its packaging standards (such as pytest, tox, Ruff, and setuptools; Rename [warns](rename.md#names-that-pytest-looks-up) about the names that pytest finds tests and fixtures by), team documentation such as a wiki, and local scripts that are not checked in.

Names that a framework looks up in a module by convention are not refused, besides those of unittest, which is in the standard library: pytest collects `test_*` functions, Sphinx calls `setup` of `conf.py`, Django reads `handler404` of a URL configuration and the uppercase names of a settings module, gunicorn calls hooks such as `post_fork` of its configuration file, a WSGI server reads `application`, doit runs `task_*` functions of `dodo.py`, IPython calls `load_ipython_extension` and `unload_ipython_extension`, and `flask run` calls `create_app`.
A new function or constant with such a name, or a renamed one, can change what the framework does.

## A part of a project

A workspace is an error, which names the directory to open instead, when:

- it is a package (it has an `__init__.py`) in another package, in a git repository, or in a directory with a `pyproject.toml`, `setup.py`, or `setup.cfg`;
- it is the `src` directory of a directory with one of those files, or is below it;
- a Python file around it imports a module of it, or a file in it imports a module of it by a name that starts above it, such as `pkg.a` in `pkg/b.py`.

The first two do not hold for a directory that has one of those files itself, and none of them does for the root of a git repository.
Nor does the first for a directory in a git repository, without such a file or a package around it, whose files import each other by names that start in it, as scripts do.
Imports are looked for in the whole git repository, but not in other repositories inside it, or else below the nearest directory above with one of those files.
Without either, only a package is checked, and only the files next to it and one directory below that are read.

An import is taken to mean the file with its name that is nearest around the importing file, and else any file with its name, so a file named like an installed package, such as `scripts/yaml.py`, can cause the error without need.
These uses from around the workspace are not seen: names in strings and in files other than `*.py` and `*.pyw`, files that do not parse, and those under hidden directories, `build`, `dist`, and `node_modules`.

## Files that are not read

The workspace is the `*.py` and `*.pyw` files under its root, with the suffix in any case, as Windows imports `mod.PY`.
These are never read, even when the program puts them on `sys.path` or runs them, so a name in them is not changed and does not cause a refusal, and the files in them cannot be refactored; a directory counts by its name wherever it is, such as `lib/python3/site-packages` or `.git/hooks`:

- virtual environments (directories with a `pyvenv.cfg`) and directories named `site-packages`: they hold installed packages, which are other people's code and copies of the program;
- directories named `.tox` and `.nox`, which hold the virtual environments of test runners, and `.eggs`, which holds packages that setuptools fetched for a build;
- directories named `.git`, `.hg`, and `.svn`, which hold the data of version control, such as old copies of files;
- directories named `__pycache__`, `.cache`, `.hypothesis`, `.ipynb_checkpoints`, `.mypy_cache`, `.pytest_cache`, and `.ruff_cache`, which hold what tools compiled, cached, or saved as checkpoints;
- directories that are links: symbolic links, and junctions on Windows, which can leave the workspace or lead back into it (a file below a link that stays in the workspace is read at its own path, see below);
- files with any other suffix, such as a stub (`.pyi`; Rename refuses when one may declare the name, with `name-in-a-stub`, and other refactorings do not look), a notebook, IPython code (`.ipy`), Cython source (`.pyx`), and a copy such as `u.py.txt`: an import does not find them, and code that runs one by its path, as `runpy.run_path` and `exec(open(...).read())` can, reads code from a data file.
  The examples of a doctest in a text file, such as `README.rst` or `tests/usage.txt`, which `doctest.testfile`, `python -m doctest`, and `pytest --doctest-glob` run, are the exception: where they mention the name, the refactoring is refused (`dynamic-access-possible`), as for a script without a suffix.

A link to a directory of the workspace, or to one that holds the workspace, gives each file below that directory another path, and so another module name, such as `pkg_link.mod` for `pkg/mod.py`.
An import by that name counts as an import of the file, as one by a shorter name does when a directory above the file may be an import root.

A file without a suffix is never changed, but it is searched for names when it is a Python script: its first line is `#!` with `python`, or it parses as Python and imports a module of the workspace.
Rename and Move Static Member refuse (`dynamic-access-possible`) when it mentions the name.

Files under other hidden directories, hidden files, and files under directories named `build`, `dist`, and `node_modules` are read only when they belong to the program: a file that is read imports them, or they import a file that is read, directly or through one another.

- An import counts by any name that the file could have if a directory above it is an import root, also in `import_module`, and in a string with the whole dotted name.
- An import of something that the same `build`, `dist`, `node_modules`, or hidden directory holds too means that copy, so `build/lib/pkg`, which setuptools writes, is not read.
- A file that does not parse, or is not UTF-8, is not read there; elsewhere it refuses every refactoring.

## Rename

- A name that may be a builtin, before or after the rename, is refused for a global that is not proven to be bound whenever it is read (`binding-would-change`); see [Rename](rename.md#names-that-are-also-builtins).
- Rename covers names (locals, parameters, functions, classes, and module-level names, including through imports of workspace modules) [methods](rename.md#methods) whose every use is proven, and some [instance attributes](rename.md#instance-attributes).
  Other attributes and fields, which are reached with `obj.name`, are not renamed and are refused with a code.
  A method is refused where a parameter, an item of a container, or `self.order` has a use of its name, since that may be any object, and in a class with a base class from another package or from most of the standard library.
- With `trustTypeHints`, Rename believes [type hints](rename.md#type-hints), so a wrong one can change behavior.
  It believes less than a type checker does.
- With `allowOpenClass`, Rename does not follow the objects of a class that is used other than by calling it, or that a library gets, so it can change behavior.
- Renaming a method or an instance attribute changes what code outside the workspace, and data saved by name (such as pickles), must use.
- Names that Python looks up by spelling at run time are not followed: `globals()`, `locals()`, `vars()`, `getattr` and its relatives, `eval`, `exec`, and keyword arguments forwarded through `**kwargs` or `functools.partial`.
  The tool refuses where it can detect them; see the refusal codes.
- Names in string annotations and other strings are not changed.
- Only the files of the workspace are changed; code outside it that imports the workspace is not seen.
  Renaming a module-level name changes the attribute of the module that other code outside the workspace may use, and renaming a parameter changes what callers outside the workspace must pass by keyword.
- The `__name__` and `__qualname__` of a renamed function, method, or class change, and so do tracebacks, `repr` (of a method that is used as a value, and also the `repr` that `dataclass` writes), and `inspect.signature`.
  A program that reads them can behave differently; the tool does not check for that.
  So does what reads the names from the source text: `ast`, `symtable`, `linecache`, and the lines of `traceback`.
- Names read with `getattr` and its relatives are found only when the name is a string literal that equals the old name; a name computed at run time is not seen, and `dir()` is not followed.
  This holds for every lookup by name, also through a module's own `__getattribute__`, `__setattr__` or `__delattr__`: Rename refuses `lib.__getattribute__("get_foo")`, but it renames `get_foo` when the name is computed, as in `getattr(lib, "get" + "_" + "foo")`, `lib.__getattribute__(name)` or `setattr(lib, name, value)`.
  The rename applies, and such a lookup then fails or finds something else.
- `sys.modules`, `importlib.import_module`, and `__import__` count for a module-level name only where they [may reach it](#module-objects-from-strings); setting an entry of `sys.modules`, or passing it on, always counts.
  `importlib.reload`, `inspect.getmodule`, `pkgutil.resolve_name`, and `runpy` count like `import_module`.
  A refactoring that has to find every call of a function, such as Replace Parameter with Value, is refused when the workspace uses `runpy.run_path` or `runpy.run_module` at all, since the program can call what they return without a name.
- A module that is used as a value (`for m in [lib]`, `mock.patch.object(lib, ...)`), imported in a class body, or bound by only one of several imports is refused only where the workspace uses the old or new name on an object that the tool does not know, or as a string.
- The names that unittest looks up are refused: `load_tests`, `setUpModule`, `tearDownModule`, and test methods.
- The names that pytest looks up are renamed, with the warning `framework-may-use` where the tool sees one: a `test*` function, a `Test*` class, a hook such as `pytest_configure`, xunit-style setup such as `setup_module`, a fixture, or a parameter of a test, hook or fixture.
  pytest then stops or starts to find the function, or looks for a fixture with the new name: the parameters and strings that name a fixture are not renamed with it, and each such parameter has a warning.
  A function counts as a fixture when a decorator is spelled `fixture`, or when it is decorated and a test, hook or fixture has a parameter with its name.
  `python_functions` and `python_classes` are read from the configuration files of pytest, beside the default; an option on the command line or in `addopts` is not.
- `getattr(Name, "x")` is accepted when `Name` is bound only by `class` statements.
- Parameters of methods, lambdas, decorated functions, and functions used as values cannot be traced; Rename accepts them only when no keyword argument with the old or the new name, and no `**` call, exists in the workspace.
  Any `**` call in the workspace therefore blocks renaming such a parameter, unless `allowKwargsAccess` is given.
- A name that is bound in a class body and also read there, such as `x = x + 1` in a class body when `x` is also global, is refused: whether the read finds the class name or the global one depends on timing.
- `lib.f` is refused where `lib` may be the module or something else, even when both work the same: a global of a package with the name of a submodule that the program imports, such as `utils = None`, a package with `__getattr__` whose submodule is not imported first, and a name that a star import may also bind.
- A self-documenting f-string, `f"{qq=}"`, prints the source text of its expression, so renaming `qq` rewrites it to keep its output: `f"qq={zz!r}"` (a format spec keeps `format`, `!s` and `!a` are kept).
  Text that cannot be copied into the literal part (it has a quote, a backslash, or a line break, which every comment and line continuation before the `=` brings) and an `=` field inside a format spec are refused (`string-names-symbol`).
  The text is taken from the source between the `{` and the `=`, past closing parentheses, comments and continuations, not rebuilt from the syntax tree; Python leaves comments out of the printed text in some versions, so a field with one is refused rather than copied.
  A renamed name in a template string's interpolation is refused too, because `Interpolation.expression` is source text.
- String annotations are evaluated by name later (`typing.get_type_hints`, `dataclasses`), and Rename does not rewrite them: a global rename is refused when any string inside an annotation contains the old or the new name as a word, and when any other string that reads as an expression naming one of them reaches a type position in the workspace (`string-names-symbol`); see [Rename](rename.md).
  A string handed to code that evaluates it as a type later is not followed when that code is outside the workspace (a library, `typing.get_type_hints` on an object made elsewhere), is reached through a method, an attribute, a return value, or a container, or finds the string by a name built at run time; such a string keeps the old spelling, and is treated like `eval` and computed names.
  A string whose value is built at run time from parts that do not name it is not seen.
  Under `from __future__ import annotations` the annotations are code and are renamed, but `__annotations__` then holds the new spelling, and the names in `__type_params__`, `inspect.signature`, and `inspect.getmembers` change with the rename; the tool does not check for programs that read them.
- Reflection that can reach the names of any module is refused for module-level names: `f_globals`, `__globals__`, `f_locals` and what else [reads the variables of a frame](rename.md#frames), also spelled in a string, as in `getattr(function, '__globals__')`, `builtins.globals` and the like, and `import __main__`.
  A namespace counts where code takes values from it: not where only names are listed (`sorted(globals())`), unless code also computes the name of a member of the module, or where the code spells another name (`globals()["OTHER"]`).
- `eval`, `exec`, and `compile` count for a module-level name in the files that see the name or its module, and everywhere when a string of the workspace has the name as a word, or a file uses it without binding it.
  When the code is one string literal, only its words count, unless it finds names itself, as with `getattr` or `globals()`.
- These functions count under every name that the program has for them, such as `from builtins import vars as other`, and also where the program uses them other than by calling them (`other = vars`), since any code may then call them.
  A module that holds one and is used as a value, as in `tools = inspect`, counts where the workspace spells the name of the function as an attribute of an unknown object or in a string.
- The namespace of a module of the standard library, such as `vars(operator)`, does not count, and neither does `vars(x)` for an object that is not known to be a module.
- A name that Python does not have is taken for a builtin only where code adds it by spelling it, as `builtins.trace = ...` or in a string.
  Code that they get from outside the Python files, or that the program puts together from parts of the name, is a limitation.
  `locals()`, `vars()`, and `dir()` without arguments count as `locals()`, including inside comprehensions (which share the function's variables) and in nested functions that read the variable.
  The [dynamic access options](rename.md#dynamic-access-options) give up behavior preservation for the code they cover.
  `unittest.mock.patch` with a path to the name is refused; a path that is put together at run time, such as `".".join(["lib", "describe"])`, is not seen.
  For finding the callee of a keyword argument they count as rebinding any global.
- Module globals can be rebound from outside (`lib.f = ...`, `setattr(lib, ...)`, `globals()[...] = ...`, a module passed around as a value): such a function is not singly defined, so its keyword arguments go to an unknown callee and a parameter that is passed by keyword is refused.
- A global of a package's `__init__` whose old or new name is also a submodule of that package, or is imported from below it, is refused (`binding-would-change`), because importing the submodule binds the same attribute.
  Any entry of the package's directory with the name counts, also a directory that holds only data, and where any file of the workspace mentions `__path__`, which code can extend, every name counts.
- The names of the strings given to `getattr`, `setattr`, `hasattr`, and `delattr` are checked against the new name too, since `hasattr(lib, "new")` would change its answer.
- `__all__` is updated only when it is a list or tuple of plain string literals changed with `=`, `+=`, `.append`, and `.extend`; where a star import of the workspace reads it, the rename is refused when other code may set or change it ([how](rename.md#star-imports)).

## Replace Parameter with Value

- Only the files of the workspace are changed: a caller outside the workspace that passes the parameter would now fail.
- The literal is created in the function's code instead of the caller's, so whether it is the same object as another equal literal (`is`, `id`) can differ; Python does not promise either way for immutable values.
- The function's signature changes, in `inspect.signature`, `__code__`, `__defaults__`, `__annotations__`, and tracebacks.
  A function that the program uses other than by calling it is refused, except in `inspect.signature(f)` and `f.__name__` (also `__qualname__`, `__module__`, and `__doc__`), so a program that counts the parameters of `inspect.signature(f)` sees one fewer.

## Extract Non-capturing Lambda / IIFE

- The new function is one more frame for each call, so recursive code reaches the recursion limit (`sys.setrecursionlimit`) at about half the depth, when the call that recurses is in the selection.
  Extract Method has the same limitation.
- Statements become a nested `def`, so their `__qualname__` gains `<locals>` parts (and so does that of a lambda or function defined inside an extracted expression), which shows in `repr` and in `pickle` by name.
  A function or class that is defined in the statements and used after them is refused for the same reason; a lambda is not.
  One that a `return` in the statements gives away is accepted, as in a decorator that ends with `return wrapper`: its `__qualname__` changes from `decorate.<locals>.wrapper` to `decorate.<locals>._extracted1.<locals>.wrapper`, and `functools.wraps` replaces it in both.
  `pickle` cannot find a name that holds `<locals>`, before or after.
- Extracting statements adds one local name, `_extractedN`, to the function (a global at module level).
  Code that lists names, such as `locals()`, `vars()`, `dir()`, `eval`, and `exec`, could see it, so the tool refuses where the function uses them.
  Traceback frames also show the new function.
- The tool refuses when a variable it would pass might not be assigned (a loop that deletes it anywhere counts, even when the loop assigns it again; it cannot prove an assignment through a loop that may not run, a `with` block that may swallow an exception, or an `if` without `else`), even when the original code would never read it on that path.
- When statements assign a variable that the function reads afterwards, they are refused inside a `try` body, a `try` clause that a finally clause follows, or a `with` body, unless the only assignment is the last step of the selection (see [Extract Non-capturing Lambda / IIFE](extract-iife.md)).
  An except clause body with no enclosing `try` or `with` is fine.
- A variable of an enclosing function that a nested function assigns (`nonlocal`) is refused when the selection uses it, because arguments are read before the selection's own code runs.
- A type alias, and a bound or default of a type parameter, counts as a function that may run at any time, and so does the body of a class with type parameters.
- A variable used by a function created in the selection must be assigned at most once, before the selection and outside any loop that contains it, and never deleted or bound by `except ... as`; otherwise the function would see a copy.
- Statements directly in a class body are refused; select an expression there instead.
- At module level, statements are accepted only when no function and no other module uses a variable they assign, and no file uses `__main__` (unless they only copy constants and names into plain names), they assign no dunder name such as `__version__` and no name of a submodule, and the module does not use names by spelling (star imports, `__all__`, `globals()`, `eval`).
  Every variable they bind is returned and assigned again, because it is a module attribute; the order in which the attributes first appear in `vars(module)` follows the order of first assignment in the text.
  A module-level loop variable or a conditionally assigned name that is not yet bound is refused, because it cannot be returned when it is unbound.
  Module-level and class-level annotated assignments and `from __future__` imports are refused.
- Lazy imports are found in the source (`lazy import`, `__lazy_modules__`, `sys.set_lazy_imports`), not when `-X lazy_imports` or `PYTHON_LAZY_IMPORTS` makes every import lazy.
- Expressions in a class body are refused when the class has a keyword such as `metaclass=`, or a base that is not a builtin class or a plain class of the same file, or the body uses `locals`, `vars`, `eval`, `exec`, or `dir`, or the expression reads a name that Python itself puts in a class body, such as `__qualname__`, `__module__`, `__doc__`, or `__firstlineno__`.
  A metaclass that a plain-looking workspace base inherits is also a risk when it defines `__prepare__`; the tool follows workspace bases only, which are plain unless they have keywords, so this applies to a base that gets its metaclass from somewhere the tool does not follow (a rare case, and not detected for classes whose bases it cannot see).
- A `return` is accepted only in statements that no path goes on after, or that end the function's body or a branch of an `if` or `match` that ends it.
  A `for` or `while` loop with a condition counts as one that can end, and so does a `with` that is not a call of the builtin `open`, since it may suppress an exception.
- A free variable of an enclosing function that is assigned after the nested function is defined is passed only in straight-line expressions; anything with a call, `and`, `or`, a conditional, or a comprehension is refused.
- A variable of an enclosing function that is not assigned exactly once before the selection is passed only when the selection reads it before its first step that could run code, and reads no global or builtin before it, so `print(value)` is refused even when no other code assigns `print`.
- A statement that follows another after `;`, or that is the one-line body of a compound statement (`if c: x = 1`), is refused as not a selection.
- An import in the statements that the rest of the function uses is returned like a variable; a later Rename sees the name as a variable instead of an import alias.
- Comment lines above the first selected statement, and after the last, stay where they are; comments between and trailing comments move with the statements.
- Generic functions and classes (type parameters), annotations, type aliases, and match patterns are not supported positions, and neither is anything inside an f-string or a template string (the `=` specifier shows the source text).

## Return from Each Branch

- Only an `if` statement with `elif` and `else` clauses is followed; an `else` block that holds another `if`, a `match` statement, and a `try` or `with` around the `if` are refused even where every path assigns the variable.
- Earlier assignments to the variable stay, even when nothing reads them any more.

## Unroll Loop

- Only a `for` over the builtin `range` with int literals, or over a tuple or list display of literals, that runs 1 to 10 times; see [Unroll Loop](unroll-loop.md).
- Each copy of the body is a separate piece of code, so functions and classes defined in the body get a code object per copy instead of one shared by all iterations, and comments in the body are repeated.
- Replacing `builtins.range` through `sys.modules` or `importlib` is not seen.

## Simplify Constant Condition

- Only literals of numbers, strings, bytes, and `None`, `not`, `and`, `or`, and comparisons between literals of the same kind count as constant, and only in the condition of an `if` or `elif`, not of a `while` or a conditional expression; see [Simplify Constant Condition](simplify-constant-condition.md).
  A condition that a name decides, such as `if DEBUG:` with `DEBUG = False`, is refused.
- The removed code can still be seen by introspection: a function's code object (`co_varnames`, `co_cellvars`, `co_freevars`, `co_consts`), a class's `__static_attributes__` (every `self.name = ...` in its methods, run or not), and line numbers change.
- A comment line after the last statement of the branch that runs keeps its indentation, as it is not part of the statement.

## Convert to Instance Method

- Only a module-level function whose calls pass `self` of a method of one class, in the same file, is converted; a recursive function is refused.
- With `allowOpenClass`, the class may be used other than by calling it, so its methods might receive other objects, and the conversion can change behavior.
- The module loses the function's name and the class gains it; code outside the workspace, `sys.modules`, `importlib`, `inspect`, and `gc` are not followed.
- Any use of `type`, `dir`, `vars`, `.__class__`, `.__func__`, or `.__dict__` anywhere in the workspace is refused, even where it cannot reach the class.

## Make Method Static

- Only a method with no decorators, of a closed class, whose every use is a call on `self` in the same file, is converted; a call on any other object is refused, even when it is an instance of the class.
- `pass: "members"` is not supported, because Python has no members that cannot change.
- The method's `__qualname__` and its type change: `Class.m` is a plain function when read from an instance, and the class's `__dict__` holds a `staticmethod`.
- Code outside the workspace, `sys.modules`, `importlib`, `inspect`, and `gc` are not followed.

## Move Static Member

- Only a `@staticmethod` or a class attribute assigned once to a constant, or a tuple of constants, moves, between closed classes at the top level of a file; the target may be in another module, or in a module that `createTarget` creates next to the source file.
- In the same file, the target must be defined before the source; in another file, no use may come before the target class is defined.
- Moving a module-level function into a class (use [Move to Module](move-to-module.md) for module-level functions) and other attribute values, such as a list or a call, are not supported, and `widenAccessibility` has no effect.
- Neither class may have type parameters, and their bodies may hold only definitions, assignments, expressions, imports, and `if`.
- Every use must be `Source.name`, where `Source` is the name of the class, or an alias of it from a from-import; `self.name`, instance uses, and `module.Source.name` are refused.
- A file that gains `from module import Target` may run the target module earlier, and a decorated definition (every `@staticmethod`) counts as running code, so that needs `allowImportChanges`; a constant attribute moved to a module of only undecorated definitions, constants, and such imports needs no option.
- A star import of either module, `__all__` in either module, and an import cycle through the target module are refused, even with `allowImportChanges`.
- A file that already uses the target class's name for something else is refused, and so is one on whose module other code sets or looks for that name.
- A static method that uses a builtin moves to another module only where nothing is seen to give either module a global of that name.
  A module object that is used as a value counts as code that may do so.
- With `allowOpenClass`, a library may get either class or an object of it, so a library that looks for the member by name can behave differently.
- The member's `__qualname__` changes, and code outside the workspace, `sys.modules`, `importlib`, `inspect`, and `gc` are not followed.

## Extract Constant

- Only the occurrences the caller gives are replaced, and only in the file that gets the constant.
- Code outside the workspace sees a new attribute of the module, and code that runs a function of the module with other globals (such as `types.FunctionType(f.__code__, {})`) would not find the constant.
- With no imports at the top of the module, the constant goes above the first statement, under any comments above that statement.

## Extract Variable

- The new variable keeps the value alive until it is assigned again or the function returns, which can be later than before, so a finalizer (`__del__`), a weak reference callback, or anything else that depends on when an object is freed can run later.
- Code outside the workspace that replaces a builtin or a module global (through `builtins`, `sys.modules`, `unittest.mock.patch`, or `builtins.__dict__`) is not seen, so a builtin or module function looked up before the expression is treated as stable; see [Extract Variable](extract-variable.md#evaluation-order).
- Code run by `eval` or `exec` in another function, and code outside the workspace that reads a caller's frame, can see the new local.
- Only expressions in a few kinds of statements of functions are supported; module level, class bodies, `while` and `elif` conditions, `with` items, `assert`, and definitions (decorators, defaults, annotations) are refused.
- Many expressions are refused because something evaluated before them may have an effect, such as a method looked up before its argument (`obj.method(f())`) or an operand that is a call; select a larger expression.
- Parentheses that the selection includes around the expression stay around the new name.

## Split Variable

- Only reads in the assignment's own block, before the next `name = value` there, are renamed; a value that can flow out of the block, around a loop, or past the next assignment through an exception is refused, even where a deeper analysis could prove it safe.
- After the split, the old variable keeps its previous value, and the new one its value, until each is assigned again or the function returns, which can be later than before, so a finalizer (`__del__`), a weak reference callback, or anything else that depends on when an object is freed can run later.
- Code run by `eval` or `exec` in another function, and code outside the workspace that reads a caller's frame, can see the new local.

## Inline Function

- Only module-level functions are inlined; methods, nested functions, and lambdas are not.
- Only calls in function bodies are inlined, and only one level: a recursive call stays a call.
- The parameters and locals of the function become locals of the caller, so the objects they hold live until the caller returns or rebinds them, which can delay finalizers.
- The traceback of an exception raised in the inlined code has one frame fewer; code elsewhere that inspects the stack (`traceback`, `inspect.stack`) is not checked, though frame access in the body is refused.
- Comment lines above the first statement of the body and between its statements are copied, and so are comments inside the returned expression, but a comment on the `return` line is not; with `inlineAll`, such a comment, the comments right above the `def`, and its docstring are [dropped](#comments-that-are-lost).
- A local that a `with` body assigns and that is used after the `with` is refused, since a context manager that swallows an exception can leave it unassigned.
- Before Python 3.14, `inlineAll` refuses a `def` with annotations, because deleting it would stop them from being evaluated.

## Module objects from strings

This applies to every refactoring that checks for code using a module-level name by its spelling.

- A string with a path to the name, such as `mock.patch("lib.describe")`, counts as a use of it that may also replace it.
  A path that is put together at run time is not seen.
- `importlib.import_module` and `__import__` are assumed to reach a name only where the workspace spells it, as an attribute or a string, or may take the values of a module's namespace without their names (`__dict__`, `vars`, `inspect.getmembers`).
  A name computed at run time, as in `getattr(module, computed_name)`, is not seen, and the refactoring can then change behavior.

## Remove Unused Import

- Only imports directly in the module, in `if TYPE_CHECKING:` directly in the module, and in functions are removed.
- An import in `if TYPE_CHECKING:` is taken never to run; code outside the workspace that sets `typing.TYPE_CHECKING` (as some documentation tools do) is not seen.
- The only import of a third-party module is refused, since running it may do something, and so is the only import of a workspace module unless it is free of import effects (see [Remove Unused Import](remove-unused-import.md#when-not-importing-cannot-be-observed)).
  Not importing such a module still leaves out writing its `__pycache__` file, and it assumes that the module's name means the workspace file, not another module on `sys.path`.
- Code outside the workspace that imports the name through the module is not seen, and neither is the code of excluded files: an excluded file that reaches the module without an import statement, such as through `exec` or `importlib`, is not detected.
- The assumption about [module objects from strings](#module-objects-from-strings) also applies to `sys.modules` here.

## Introduce Guard Clause

- Only one `if` is restructured at a time, and an `if` without `else` only where it is the last statement of a function or loop body (possibly inside `with` blocks that are last there), or where `return`, `raise`, `break`, or `continue` follows it.

## Split And-Condition and Join Nested Ifs

- Both rely on CPython testing the truth of each operand of `and` in a condition once (see [Split And-Condition](split-and-condition.md#why-it-preserves-behavior)); other Python implementations are not checked.
- An `if` with `else` or `elif` is refused, since the `else` would have to be duplicated or would belong to a different condition.
- Split And-Condition splits only at the first `and`; Join Nested Ifs joins only two ifs at a time.

## Consolidate Duplicate Conditional Fragments

- Only `if` chains with an `else`, and only the statement that every branch ends with; a statement that every branch starts with is not moved before the `if`, and `match` statements are not supported.
- The copies become one source line, so a warning that Python shows once per location (the default filter) is shown once for the statement instead of once for each copy.

## Move Statement into Branches

- Only a statement right after an `if` chain with an `else`; `match` statements are not supported.
- A branch whose last statement is `return`, `raise`, `break`, or `continue` gets no copy; a branch that always leaves in another way (such as a nested `if` whose branches all return) gets an unreachable copy.
- Each copy is a separate source line, so a warning that Python shows once per location (the default filter) can be shown once for each copy.

## Chain Exclusive Ifs

- Only conditions `name == literal` on one local variable, with int, bool, str, or `None` literals, are chained, and only two statements at a time.
- Without `allowCustomEquality`, the variable must be assigned only literals, so a parameter or a value read from elsewhere is refused; with it, an object whose `__eq__` has effects, raises, or is true for two of the literals changes behavior.
- The second statement's conditions are no longer evaluated after a branch of the first ran, so a trace function (`sys.settrace`) sees fewer line events.

## Introduce Empty Conditional, Remove Empty Conditional, and Replace Condition with Known Value

- Conditions are made only of `name == literal`, `name != literal`, `name is None` (or `True`, `False`, `...`), and `name`, on locals and parameters, with `not`, `and`, and `or`.
  `name` alone is refused for a parameter, because the truth of a list can change.
- With `allowUnprovenBoolean`, `name` and `name.attribute` alone are assumed to be plain booleans; a list, an object with `__bool__`, a property, or a missing attribute then changes behavior, and so does `setattr` or `__dict__` that sets the attribute between two tests of it.
- With `allowFewerEvaluations`, Remove Empty Conditional drops any condition, with what evaluating it did.
- Without `allowCustomEquality`, a variable that is compared with `==` must be assigned only literals and results of `not`, `is`, and `in`; with it, an object whose `__eq__` or `__ne__` is not like that of the builtin types changes behavior.
- Replace Condition with Known Value looks only at `if` statements that have the selection in a branch: not at an earlier `if x is None: return`, a `while`, a conditional expression, or an operand of the same `and`.
- It refuses a variable that is bound anywhere in the statement that holds the selection, and anywhere in a loop around it inside the branch, although some of these bindings run later.
- A trace function (`sys.settrace`) sees the lines of the new `if`.

## Introduce Parameter

- Without `useDefaultValue`, only functions whose every call is found: no methods, decorated functions, or functions that are used as a value.
- The parameter gets no annotation, and other places with the same expression stay.
- The signature changes, in `inspect.signature`, `__code__`, `__defaults__`, and tracebacks, and the expression runs in the caller's frame; the frame of the function is not checked for code that a call in the expression runs.
- The value lives until the function ends, where it may have been freed earlier: `open(path).read()` with `open(path)` selected.
- A call that fails because it passes one argument too many can succeed after `useDefaultValue`; only calls that the tool can follow are checked.

## Remove Unused Returned Value

- Only functions whose every call is found: no methods, decorated functions, or functions that are used as a value.
- Only values of a tuple that every `return` writes out, not the only value of a function.
- Every call must take the values apart in an assignment of its own, or be a statement; `f()[1]` and `return f()` are refused.
- With `allowEarlierRelease`, the value is freed earlier, which a finalizer (`__del__`), a weak reference, or an object such as a `TemporaryDirectory` shows.

## Extract Method

- The limits of [Extract Non-capturing Lambda / IIFE](#extract-non-capturing-lambda--iife) hold, and so does what a program can observe about itself: the new frame, and so `warnings.warn(..., stacklevel=2)` and `logging` in the selection name another line or function.
  A class, function, or lambda that the selection defines has the new function in its `__qualname__` (`compute_tax.<locals>.Point`), which the `repr` of a `dataclass` and the traceback of an uncaught exception show.
- The new function is always a function of the module, also for a selection in a method; the tool does not make methods, static methods, or nested functions, and does not extract from module level or a class body.
  It does not declare type parameters, so a selection that uses a type parameter of the generic function or class around it is refused.
- The name must be unused in the whole file, also as an attribute or a keyword of a call, which refuses names that would have been fine.
- The module has a new name, and only code that spells it is refused.
  Code that lists the names of the module sees it: `dir`, `vars`, `globals()`, `locals()`, `inspect.getmembers`, `pydoc`, and a doctest that calls `dir()` or `globals()`, also on a module object that the program gets where the tool does not follow it: from `importlib.import_module`, `__import__`, or `runpy`, from `sys.modules` (also as `os.sys.modules`), through its package (`m = shop.prices`, `getattr(shop, name)`), from a string annotation that evaluates to the module, from a string with the name of the module (`help("prices")`, `pydoc.resolve`, `unittest.TestLoader.loadTestsFromName`, `mock.patch.dict("prices.__dict__")`) where no string or attribute spells the new name, or from `__globals__` or `f_globals`.
  So does code that reads a name computed at run time, as in `getattr(module, prefix + "tax")`, and code outside the workspace.
- Code that reads the source or the code object of the enclosing function (`inspect.getsource`, `dis`) sees the call.
  Code objects are not refused: the code of the enclosing function run with other globals fails where it calls the new function, as in a function that `types.FunctionType(f.__code__, {})` makes, or a function of another module that `g.__code__ = f.__code__` gives the code to, and so does the code that `gi_code`, `cr_code`, `ag_code`, `f_code`, `dis.Bytecode(...).codeobj`, or a callback of `sys.monitoring` gives.
- Code that the tool does not analyze is refused only where it spells the new name: a doctest (also one in a text file), code in a string that a library runs, or a script without a suffix.
  Another Python that the program starts (`sys.executable`, `python -c`, `uv run`), whose code may be built at run time, and files that are not Python source, such as a Makefile, `tox.ini`, or a workflow, are not searched, so code there that lists the names of the module sees the new function.
- The tool does not add the blank lines of a style guide around the new function.

## Extract Generator

- Statements inside a `try` or `with`, and async generators, are refused.
- `gi_yieldfrom` and the tracebacks show the extra generator.

## Replace Duplicate Function

- Only whole module-level functions of one file, with matching names of parameters and locals; duplicated blocks are not handled.
- Stack introspection (such as `inspect.stack`) and loggers obtained elsewhere can show the kept function's name instead.

## Move to Module

- Only module-level functions move, only into an existing module or a new one next to the source, and only to places that already import it or where importing it does nothing observable.
- Whether a new module would hide an installed one is checked in the environment that runs riktig-py, which may not be the program's.
- A body may use the source's imports but not its other globals.
- With `allowImportChanges`, a module's code can run earlier, later, or not at all.
- `__module__`, tracebacks, and code outside the workspace that imports the function from its old module see the change.

## Add Override Marker

- What a base class is, the source says: code that replaces a class, a metaclass or the marker while the program runs is not looked for, and neither is a metaclass that leaves out a member or a base class, or `_ignore_` of an `Enum`.
- A base class from outside the workspace and the standard library is not known, although type checkers may know it.
  Its metaclass is not known either: one with a `__prepare__` that answers the name of the marker could give the method another decorator.
- Code outside the workspace that reads the attribute that `typing.override` sets on a method is not seen, nor code that copies or lists all attributes of a function.
- Code that lists the names of a module, or looks for a name that it computes, can find the import of the marker.
  Code that lists the loaded modules, such as `len(sys.modules)`, sees what the import loads.
- For a project that declares no version of Python, the version that is checked decides whether `typing` has the marker.
  Classifiers such as `Programming Language :: Python :: 3.8`, `.python-version`, and the environments of tox are not read, and neither is a marker in another file that only a computed import or a package of a third party gives.
- A file with the name of a module that `typing` or `typing_extensions` loads, such as `types.py`, counts only where it is certainly first on the import path: at the root, in `src`, next to a script that runs the file, or in a directory that code names exactly.
- A method under an `if` in the body of a class gets a marker only with the cursor on it, and not with the cursor on the class.
- `typing_extensions` counts only where `[project]` in `pyproject.toml` lists it in `dependencies`, and not from Poetry's table, `setup.cfg`, `setup.py` or a file of requirements.
  Before Python 3.11, the tool does not read that list, so it never adds that import.
- The import that the other files have is not added to a file that may run as a script, unless its imports at the top need the same package, and not from a module that defines more than the marker.
  A module in no package gives its marker only to files next to it, and not where the project has a `pyproject.toml`, `setup.py` or `setup.cfg` that says what is installed.
- A build that leaves out a single module of a package, a program outside the workspace that runs a file of a package by its path, and code that lists the attributes of a package or computes a name to look up in `sys.modules`, are not seen: the new import of a module of the project could fail there, or be noticed.
  The module is taken to work on Python 3.5.0 and 3.5.1 too, which have no `typing.TYPE_CHECKING`.
- What importing `typing_extensions` does is known from its source, and not checked for the version that the project gets.
- Whether a type checker accepts the marker is not checked.
  Type checkers also ask for it on methods that only their declarations of the standard library have, which are refused.
- Which members the standard library has depends on the Python that is checked: `visit_Num` of an `ast.NodeVisitor` gets the marker with 3.12, but `ast.Num` is gone in 3.14, and a type checker that is set to that version rejects the marker.
  Check against the version that the type checker is set to.
- Stub files (`.pyi`) are not changed.

## Add Type Annotation

- Variables in the body of a class are refused, and so is an attribute that is assigned outside a function.
- A variable gets its type only where it is assigned: `x: int` without a value is not added.
- Whether the type is right is not checked, nor whether an import of `typeImports` finds something.
- With `typeImports`, the names of the types exist only for type checkers, so code outside the workspace that evaluates the type fails with a `NameError`.
- `typeImports` needs a name that is new in the file: a function that imports `Order` itself is enough for a refusal (`type-import-name-taken`).
- Where the file does not import `TYPE_CHECKING` yet, `typeImports` adds it, and runs `typing` if nothing did before.
  Code that lists the names of the module sees it, as `dir(settings)` does, and so does code that finds it by a name or in a string that it computes.
- Code outside the workspace that reads annotations is not seen: a documentation generator, or a framework that finds the module or a test by itself, as pytest and its plugins do.
  Plugins such as pytest-asyncio, anyio, Hypothesis and typeguard get every test, with a mark of pytest or without one, and may read its annotations.
- `__annotations__`, `inspect.signature`, `help`, and the source text show the type; that is refused only where the workspace may read it.
- Code that finds a function by a name that it computes, by `eval` or `exec`, or through a frame is not looked for.
  The program can behave differently when that code also reads the annotations, or gives the function to a library that does, as in `inspect.signature(getattr(order, name))`.
  Such a reader can also fail: `typing.get_type_hints` raises a `NameError` for a type that is imported only under `if TYPE_CHECKING:`.
- Code that deletes or replaces the name of a type is looked for only where the module that gets the type shows it, as `del Any` does.
  It is not looked for in what other modules do, nor where it goes through the globals of a function, a frame or a module, `setattr`, `delattr`, `exec`, `builtins`, `sys.modules`, `mock.patch`, `reload` or `gc`.
  The `def` below then fails with a `NameError` when it runs, once `price` has the type `Any`:

  ```python
  from typing import Any

  def drop(): ...

  drop.__globals__.pop("Any")

  def total(price): ...
  ```

  That happens only where Python evaluates annotations: before Python 3.14, and without `from __future__ import annotations`.
- Code that replaces a mark of pytest, as `pytest.mark.skip = register` or `mock.patch("pytest.mark.skip")` does, is not looked for.
  The program can behave differently when the replacement reads the annotations of the function that it decorates.
- With `allowAnnotationReaders`, a reader that you vouched for can do something else because of the type.
  A framework outside the standard library that certainly uses the types, such as click, attrs or pydantic, only gives the warning, and so does `singledispatch` that comes from a library, as in `@library.show.register`.
- With `allowAnnotationReaders`, there is one warning for each place where a function is used as a value, which names one of the things that may read annotations, and one for the first place where a library gets an object of its class: check the others yourself.
- Code that lists the names of a module, as with `globals()`, can see the `__annotations__` that its first variable with a type adds.

## Change Type Annotation

- The limits of [Add Type Annotation](#add-type-annotation) hold for the new type and for the old one.
  Where the program deletes the name of the old type dynamically, its `def` fails before the change, and may not after it.
- For a variable of a class, code that gets the annotations from an object by a computed name is not looked for, as in `getattr(type(order), name)`.
- A type on several lines becomes one on one line, which changes the line numbers below it.

## Reorder Parameters

- Only functions, not methods or `__init__`, and only when every use of the function is a call that the tool can find.
- Calls outside the workspace pass their arguments in the old order, and still run.
- Values of parameters that nothing else uses are freed in another order when a call returns.
- See [Reorder Parameters](reorder-parameters.md#limitations).

## Extract Object from Arguments

- Only module-level functions, called by name or as `m.function(...)` where `m` names the module itself (not `package.m.function(...)`); every call must pass at least one grouped parameter, next to each other.
- A method is accepted only when its class is closed and every call is `self.method(...)` inside the class; a `getattr` with a computed name, or a string spelled like the method, anywhere in the workspace refuses it.
- `__init__` is accepted only when nothing in the workspace uses `type`, the `builtins` module, or `.__class__`, even where that could not give the class.
- A file that calls the function gains the new type's name in its `from` import, so the name must be unused in that file and the file must not be star-imported.
- Signature introspection and code outside the workspace see the new parameter.

## Change Comment and Remove Comment

- They prove that the program stays the same, not that the new text is true or that the old one was not needed.
- The warning `tool-may-read-comment` is only for the [comments that the tool knows](change-comment.md#comments-that-other-tools-read).
- A comment in an f-string that has `=` anywhere in its fields, or in a t-string, is refused, also where the text around it is not recorded.
- They do not wrap lines, and do not move a comment after code to a line of its own.

## The semantic model

- The scope analysis is the tool's own, written from the Language Reference and cross-checked against CPython's `symtable`; it refuses a file where the two disagree.
- Which scopes annotations are evaluated in depends on the Python version (annotation scopes exist from Python 3.14, unless `from __future__ import annotations` is used), and the tool follows the [version that it checks against](#one-version-of-python).
- Code nested too deeply for the interpreter that runs the tool is an error, and nothing is changed.
  Python 3.12 and 3.13 allow about 3,000 levels on Windows and 10,000 on Linux, and an expression such as `a + b + c` nests one level for each `+`; later versions allow more.
- Imports are resolved from the workspace's paths alone: an installed package that shadows a workspace module, or a directory outside the workspace that PYTHONPATH names, is not seen.
  An import by a name that means nothing from the root, such as `import prices` for `app/prices.py`, may mean every file with that name below any directory, as it does in a script next to the file, or in a test with `app` on its path.
  Every refactoring then counts it as a use that it cannot change, and that may set a name of the module, subclass its classes, or give their objects to a library.
  Where the name already means a file at the root, or a module of Python, an import may mean another file too only when something in the workspace puts that file first: a script next to it that runs the import, or a change to the import path.
  A file with a relative import directly in the module is not taken for a script, since Python can run it only as part of its package.
  So are changes to the import path in the workspace: code that changes `sys.path`, `sys.meta_path` or `sys.path_hooks` in any way but reading it, calls of `site` that add directories, `.pth` files, and any file that names PYTHONPATH, other than a [developer script](#references-outside-the-program).
  Where a module name involved may then mean another file of the workspace, the two refactorings refuse (`module-may-have-another-name`).
  The setting `pythonpath` of pytest, in `pyproject.toml`, `pytest.ini`, `tox.ini` or `setup.cfg`, counts as putting its directories first.
  A change to an unknown directory is not taken to hide a module of Python, such as `logging` behind `app/logging.py`.
  Only `sys.path.insert` or `sys.path.append` of a directory computed from `__file__` with `os.path` and literals is resolved to that directory; any other change may put any directory of the workspace first.
- Move Static Member and Move to Module add an import of a module only when some file imports, not relatively, from the same import root and package, which shows that the name works, or, for Move to Module, when both files are in one directory that is not a package.
  They do not add one to a file of a package that may run as a script and imports nothing from its package, since the import root of a script is its own directory.
- Source files must be UTF-8.
