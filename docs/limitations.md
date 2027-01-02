# Refusals and limitations

A refusal says why, `riktig-py explain-refusal <code>` explains its code, and the page of each refactoring says what it accepts.
This page lists what else can surprise: changes that the tool does not see, and assumptions.
The specification's [limitations](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/limitations.md), such as reflection, serialization by name, and comments and strings that are not updated, hold too.

## One version of Python

Riktig checks a change against one version of Python, which the project or the caller [names](command-line.md#the-python-version), and does **not** ensure that it is valid on others.
For example, `@(lambda: loud)()` is a syntax error before Python 3.9, and `inlineAll` deletes a `def` whose annotations call a function, which Python runs before 3.14.
Choose the lowest version that the project supports, and run the tests on the others.

## What a program can observe about itself

These are not behavior for any refactoring, and are neither refused nor warned about unless another section says so.

- [Reflection](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/limitations.md#reflection-and-dynamic-access): lists of members (`dir`, `inspect.getmembers`, `vars(obj)`, `__dict__`, `__static_attributes__`), `__name__`, `__qualname__`, `__module__`, `__annotations__`, `inspect.signature`, `__defaults__`, code objects (`__code__`), and `repr` show the change.
  Some uses are refused, because they could also reach a value by its name.
- [Line numbers and frames](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/limitations.md#line-numbers-change): tracebacks, `inspect.stack()`, `warnings` (`stacklevel`, and the default filter that shows a warning once per line), `logging` (`stacklevel`, `funcName`, `lineno`), trace functions (`sys.settrace`), and the `gi_yieldfrom` of a generator.
- The source text, as read by `inspect.getsource`, `ast`, `symtable`, `linecache`, or `dis`.
- When an object is freed (garbage collection timing), which Python does not promise, and so when `__del__`, a weak reference callback, the flush of an unclosed file, or the `finally` of an unfinished generator runs.
  A refactoring that adds a variable, or moves one to another function, can keep an object longer or free it earlier.
  Extract Non-capturing Lambda / IIFE [returns](extract-iife.md#objects-that-clean-up-when-they-are-freed) every variable that may hold more than plain values, except where it cannot, so objects live at least as long as before, but what the statements release is freed only when the call returns.
  Cleanup at a fixed point in the code, such as a `with` statement or an explicit `close()`, is preserved.
- Which globals a finalizer (`__del__`) still finds while Python exits: Python clears first those whose names start with one underscore, then the others in the order they were first assigned.
  A function made by Extract Method can be gone by then, so the call fails, which Python prints and ignores.
  Rename that adds or removes the underscore, and Move Static Member, change what is left in the same way.
- Names in error messages, such as that of a `NameError`.
- Dispatch on the name of a class or function, as in `getattr(self, "visit_" + type(node).__name__)`, which `ast.NodeVisitor` also does.
- The order of `locals()` in a function.
- Whether two equal constants are one object (`is`, `id`).
- Warnings of the compiler, such as `SyntaxWarning: "is" with 'int' literal`: moving a literal out or in can remove or add one.
  A program that turns warnings into errors then compiles where it did not, or the reverse.
- Names that are computed at run time, and code in strings, except where a refactoring [detects it](rename.md#names-in-strings).
- A library that looks for an attribute by name on an object of the workspace, or calls a function of the workspace with keyword arguments of its own, where the object or function reaches it by a path that is [not](move-static-member.md#objects-that-a-library-gets) [followed](rename.md#parameters-and-keyword-arguments), such as a container, a computed name, an attribute hook, or `gc`.
- Files that are not Python source in the workspace: templates, notebooks, stubs, compiled modules, saved data such as pickles, and data files of the application that name a module or attribute.
  Only the files that Python, its standard library, and the packaging standards resolve names from are read, as text:
  - the scripts and entry points of `pyproject.toml` (also Poetry's), of `setup.cfg`, and of `entry_points.txt` anywhere in the workspace;
  - `.ini`, `.cfg`, `.conf`, `.json`, `.yaml`, `.yml`, and `.toml` files that look like a configuration for `logging.config`.

  Directories that start with a dot are not searched for them, and one that cannot be read is an error.
  Rename and Move Static Member refuse a name when one of these files has it as a word and also the first part of the name of its module.
- With Python 3.6, how often the operands of `and` and `or` in a condition are tested for truth, which depends on the length of the code around it, and which only a `__bool__` or `__len__` with an effect sees.
  With Python 3.5 the same happens only in code of 64 KB or more.

## Visible outside the workspace

The workspace is taken for the whole program, so code outside it is neither seen nor updated.
A refactoring that renames, removes, or moves something that such code could use, or changes its signature, reports the warning `visible-outside-workspace`, and never refuses for that.
Such code could use what a module's `__all__` lists, and what has no name on its path (package, module, class, own name) that starts with an underscore, other than a dunder name, also through a public module that imports it from a private one.
A parameter counts like its function, unless it can only be passed by position.
Variables of a function, and what a function defines, never count.
A star import that makes a private module's name public is not followed.

## Comments that are lost

A refactoring that would lose a comment or a docstring drops it, and reports the warning `comment-lost` where it was.
Only Make Method Static refuses: a call with a comment or line break between `self` and the name of the method (`call-not-convertible`).

## References outside the program

These references are not checked or changed: developer scripts in any language, makefiles, Dockerfiles, CI workflows, the configuration of tools that are not part of Python or its packaging standards (such as pytest, tox, and Ruff), documentation, and files that are not checked in.

Names that a framework looks up by convention are not refused, besides those of unittest: `test_*` for pytest (Rename [warns](rename.md#names-that-pytest-looks-up)), `setup` in Sphinx's `conf.py`, `handler404` and the settings of Django, the hooks of gunicorn, a WSGI `application`, `task_*` of doit, `load_ipython_extension`, and `create_app` for `flask run`.
A new, renamed or removed name of this kind can change what the framework does.

## A part of a project

A workspace is an error, which names the directory to open instead, when:

- it is a package (it has an `__init__.py`) in another package, in a git repository, or in a directory with a `pyproject.toml`, `setup.py`, or `setup.cfg`;
- it is the `src` directory of a directory with one of those files, or is below it;
- a Python file around it imports a module of it, or a file in it imports a module of it by a name that starts above it, such as `pkg.a` in `pkg/b.py`.

The first two do not hold for a directory that has one of those files itself, nor the first for a directory of scripts in a git repository whose files import each other by names that start in it.
None holds for the root of a git repository.

Imports are looked for in the git repository, or else below the nearest directory above with one of those files.
Without either, only a package is checked, against the files next to it and one directory below that.
An import is taken to mean the nearest file with its name, so a file named like an installed package, such as `scripts/yaml.py`, can cause the error without need.
Names in strings, files that do not parse, and files under hidden directories, `build`, `dist`, and `node_modules` are not seen here.

## Files that are not read

The workspace is the `*.py` and `*.pyw` files under its root, with the suffix in any case.
These are never read, even when the program imports or runs them:

- virtual environments (directories with a `pyvenv.cfg`), and directories named `site-packages`, `.tox`, `.nox`, and `.eggs`;
- directories named `.git`, `.hg`, and `.svn`;
- directories named `__pycache__`, `.cache`, `.hypothesis`, `.ipynb_checkpoints`, `.mypy_cache`, `.pytest_cache`, and `.ruff_cache`;
- directories that are symbolic links or junctions;
- files with any other suffix, such as stubs (`.pyi`; only Rename refuses when one may declare the name, with `name-in-a-stub`), notebooks, `.ipy`, `.pyx`, and copies such as `u.py.txt`, even when code runs one by its path.

A link to a directory of the workspace, or to one that holds it, gives each file below another module name, such as `pkg_link.mod`, and an import by that name counts as an import of the file.

These are not changed, but are refused (`dynamic-access-possible`) when they mention the name:

- the examples of a doctest in a text file, such as `README.rst`;
- a Python script without a suffix: its first line is `#!` with `python`, or it parses as Python and imports a module of the workspace (Rename and Move Static Member).

Hidden files, and files under hidden directories, `build`, `dist`, and `node_modules`, are read only when they belong to the program: a file that is read imports them, or they import one, directly or through one another.

- An import counts by any name that the file could have if a directory above it is an import root, also in `import_module`, and in a string with the whole dotted name.
- An import of something that the same directory holds too means that copy, so `build/lib/pkg`, which setuptools writes, is not read.
- A file there that does not parse, or is not UTF-8, is ignored; elsewhere it refuses every refactoring.

## Module objects from strings

This applies to every refactoring that checks for code using a module-level name by its spelling.

- A string with a path to the name, such as `mock.patch("lib.describe")`, counts as a use of it that may also replace it.
- `importlib.import_module`, `__import__`, and their like (`importlib.reload`, `inspect.getmodule`, `pkgutil.resolve_name`, `runpy`) are assumed to reach a name only where the workspace spells it, as an attribute or a string, or may take the values of a module's namespace without their names (`__dict__`, `vars`, `inspect.getmembers`).
- A path or name that is put together at run time, as in `getattr(module, computed_name)`, is not seen, and the refactoring can then change behavior.

## Rename

- Rename covers locals, parameters, functions, classes, and module-level names, [methods](rename.md#methods) whose every use is proven, and some [instance attributes](rename.md#instance-attributes).
  Other attributes, reached with `obj.name`, are refused.
  A method is refused where a parameter, an item of a container, or `self.order` has a use of its name, and in a class with a base class from another package or from most of the standard library.
- With `trustTypeHints`, a wrong [type hint](rename.md#type-hints) can change behavior; with `allowOpenClass`, so can objects of a class that is used other than by calling it, or that a library gets.
  The [dynamic access options](rename.md#dynamic-access-options) give up behavior preservation for the code they cover.
- A name that [may be a builtin](rename.md#names-that-are-also-builtins), before or after the rename, is refused for a global that is not proven to be bound whenever it is read (`binding-would-change`).
  A name that Python does not have is taken for a builtin only where code adds it by spelling it, as in `builtins.trace = ...` or in a string.
- Names that Python looks up by spelling at run time are not followed: `globals()`, `locals()`, `vars()`, `getattr` and its relatives, `eval`, `exec`, a module's own `__getattribute__`, `__setattr__` or `__delattr__`, and keyword arguments forwarded through `**kwargs` or `functools.partial`.
  The tool refuses where the old or the new name is spelled out; a computed name, as in `getattr(lib, "get" + "_" + "foo")`, and `dir()` are not seen, and such a lookup then fails or finds something else.
- `eval`, `exec`, and `compile` count for a module-level name in the files that see the name or its module, and everywhere when a string of the workspace has the name as a word, or a file uses it without binding it.
  Of code in one string literal only the words count, unless it finds names itself, as with `getattr`.
  Code that comes from outside the Python files, or is put together from parts of the name, is not seen.
- `sys.modules`, `importlib.import_module`, and `__import__` count only where they [may reach the name](#module-objects-from-strings); setting an entry of `sys.modules`, or passing it on, always counts.
- Reflection that can reach the names of any module is refused for module-level names: `f_globals`, `__globals__`, what else [reads the variables of a frame](rename.md#frames), also spelled in a string, `builtins.globals` and the like, and `import __main__`.
  A namespace counts where code takes values from it, not where it only lists names (`sorted(globals())`) or spells another name (`globals()["OTHER"]`).
- These functions count under every name that the program has for them, and where it uses them other than by calling them (`other = vars`).
  `vars(x)` for an object that is not known to be a module does not count, and neither does the namespace of a module of the standard library.
- A module that is used as a value (`for m in [lib]`), imported in a class body, or bound by only one of several imports is refused only where the workspace uses the old or new name on an object that the tool does not know, or as a string.
- `lib.f` is refused where `lib` may be the module or something else: a global of a package with the name of an imported submodule, a package with `__getattr__` whose submodule is not imported first, and a name that a star import may also bind.
- A global of a package's `__init__` whose old or new name is also an entry of the package's directory, or is imported from below it, is refused (`binding-would-change`).
  Where any code uses `__path__`, or `submodule_search_locations`, every name counts.
- A name that is bound in a class body and also read there, such as `x = x + 1` when `x` is also global, is refused.
- Module globals can be rebound from outside (`lib.f = ...`, `setattr(lib, ...)`, `globals()[...] = ...`): a parameter of such a function that is passed by keyword is refused.
- Parameters of methods, lambdas, decorated functions, and functions used as values are accepted only when no keyword argument with the old or the new name, and no `**` call, exists in the workspace (unless `allowKwargsAccess` is given).
- The names that unittest looks up are refused.
  The names that [pytest looks up](rename.md#names-that-pytest-looks-up) are renamed, with the warning `framework-may-use`: pytest then stops or starts to find the function, or looks for a fixture with the new name, since the parameters and strings that name a fixture are not renamed with it.
  Of `python_functions` and `python_classes`, an option on the command line or in `addopts` is not read.
- `__all__` is updated only when it is a list or tuple of plain string literals changed with `=`, `+=`, `.append`, and `.extend`; where a star import of the workspace reads it, the rename is refused when other code may set or change it ([how](rename.md#star-imports)).
- Other strings are not changed.
  A global rename is refused when a string in an annotation contains the old or the new name as a word, or a string that names one of them reaches a type position (`string-names-symbol`).
  A string that is evaluated as a type out of sight (by a library, or reached through a method, an attribute, a return value, a container, or a computed name) keeps the old spelling.
- A self-documenting f-string, `f"{qq=}"`, is rewritten to keep its output: `f"qq={zz!r}"`.
  Text with a quote, a backslash, a line break or a comment, an `=` field inside a format spec, and a name in the interpolation of a template string are refused (`string-names-symbol`).

## Replace Parameter with Value

- A caller outside the workspace that passes the parameter fails.
- A function that the program uses other than by calling it is refused, except in `inspect.signature(f)` and `f.__name__` (also `__qualname__`, `__module__`, and `__doc__`), so a program that counts the parameters of `inspect.signature(f)` sees one fewer.
- Like every refactoring that has to find every call of a function, it is refused when the workspace uses `runpy.run_path` or `runpy.run_module` at all.

## Extract Non-capturing Lambda / IIFE

- The new function is one more frame for each call, so recursive code reaches the recursion limit (`sys.setrecursionlimit`) at about half the depth, when the call that recurses is in the selection.
- What the selection defines gains the new function in its `__qualname__`, such as `decorate.<locals>._extracted1.<locals>.wrapper`.
  A function or class that is defined in the statements and used after them is refused for that reason, but not a lambda, nor one that a `return` in the statements gives away.
- A variable that might not be assigned when it is passed is refused, even when the original code would never read it on that path.
- At module level, the order in which attributes first appear in `vars(module)` can change.
- A metaclass with `__prepare__` that a plain-looking base class gets from somewhere the tool does not follow is not detected for an expression in a class body.
- Lazy imports are found in the source (`lazy import`, `__lazy_modules__`, `sys.set_lazy_imports`), not when `-X lazy_imports` or `PYTHON_LAZY_IMPORTS` makes every import lazy.
- An import in the statements that the rest of the function uses is returned like a variable; a later Rename sees a variable instead of an import alias.
- See [the page](extract-iife.md#refusals) for the many places and statements that are refused.

## Extract Method

- The limits of [Extract Non-capturing Lambda / IIFE](#extract-non-capturing-lambda--iife) hold.
- The new function is always a function of the module, also for a selection in a method.
- The name must be unused in the whole file, which refuses names that would have been fine.
- The module has a new name, and only code that spells it is refused, also in a doctest, code in a string, or a script without a suffix.
  Not seen is code that reads a computed name, or that lists the names of the module: `dir`, `vars`, `globals()`, `inspect.getmembers`, `pydoc`, and doctests, also on a module object from `importlib`, `runpy`, `sys.modules`, its package, a string with its name, `__globals__`, or `f_globals`.
  Neither is another Python that the program starts, nor files that are not Python source.
- Code objects are not refused: the code of the enclosing function run with other globals, as in `types.FunctionType(f.__code__, {})` or `g.__code__ = f.__code__`, fails where it calls the new function.

## Extract Variable and Split Variable

- Code run by `eval` or `exec` in another function, and code outside the workspace that reads a caller's frame, can see the new local.
- Code outside the workspace that replaces a builtin or a module global is not seen, so one looked up before the expression is [treated as stable](extract-variable.md#evaluation-order).
- A value that can flow out of the block, around a loop, or past the next assignment through an exception is not split, even where a deeper analysis could prove it safe.

## Extract Constant

- Code that runs a function of the module with other globals (such as `types.FunctionType(f.__code__, {})`) does not find the constant.

## Inline Function

- The parameters and locals of the function become locals of the caller, so what they hold can live longer.
- A comment on the `return` line is not copied; with `inlineAll`, such a comment, the comments right above the `def`, and its docstring are [dropped](#comments-that-are-lost).
- Before Python 3.14, `inlineAll` refuses a `def` with annotations, because deleting it would stop them from being evaluated.

## Replace Duplicate Function

- Stack introspection and loggers obtained elsewhere can show the kept function's name instead.

## Introduce Parameter

- The expression runs in the caller's frame, and the function's frame is not checked for code that a call in the expression runs.
- The value lives until the function ends, where it may have been freed earlier: `open(path).read()` with `open(path)` selected.
- A call that fails because it passes one argument too many can succeed after `useDefaultValue`; only calls that the tool can follow are checked.

## Remove Unused Returned Value

- With `allowEarlierRelease`, the value is freed earlier, which a finalizer, a weak reference, or an object such as a `TemporaryDirectory` shows.

## Reorder Parameters

- Calls outside the workspace pass their arguments in the old order, and still run.
- Values of parameters that nothing else uses are freed in another order when a call returns.

## Convert to Instance Method, Make Method Static, and Move Static Member

- Uses through `sys.modules`, `importlib`, `inspect`, and `gc` are not followed.
- With `allowOpenClass`, the methods of a class that is used other than by calling it might receive other objects.
- After Make Method Static, `Class.m` is a plain function when read from an instance, and the class's `__dict__` holds a `staticmethod`.
  `pass: "members"` is not supported, because Python has no members that cannot change.

## Move Static Member

- With `allowOpenClass`, a library that gets either class or an object of it, and looks for the member by name, can behave differently.
- With `allowImportChanges`, the target module can run earlier.
- `widenAccessibility` has no effect.

## Move to Module

- Whether a new module would hide an installed one is checked in the environment that runs riktig-py, which may not be the program's.
- With `allowImportChanges`, a module's code can run earlier, later, or not at all.

## Remove Unused Import

- An import in `if TYPE_CHECKING:` is taken never to run; code outside the workspace that sets `typing.TYPE_CHECKING` (as some documentation tools do) is not seen.
- Not importing a module leaves out writing its `__pycache__` file.
  The name of a workspace module is taken to mean the workspace file, not another module on `sys.path`.
- An excluded file that reaches the module without an import statement, such as through `exec` or `importlib`, is not detected.
- What is assumed about [module objects from strings](#module-objects-from-strings) also applies to `sys.modules` here.

## Conditionals

- Split And-Condition and Join Nested Ifs rely on CPython testing the truth of each operand of `and` in a condition once ([why](split-and-condition.md#why-it-preserves-behavior)); other Python implementations are not checked.
- Move Statement into Branches gives an unreachable copy to a branch that always leaves other than by a last `return`, `raise`, `break`, or `continue`.
- Return from Each Branch keeps earlier assignments to the variable, even when nothing reads them any more.
- With `allowUnprovenBoolean`, `name` and `name.attribute` alone are assumed to be plain booleans; a list, an object with `__bool__`, a property, a missing attribute, or `setattr` or `__dict__` that sets the attribute between two tests then changes behavior.
- With `allowFewerEvaluations`, Remove Empty Conditional drops any condition, with what evaluating it did.
- With `allowCustomEquality`, an object whose `__eq__` or `__ne__` is not like that of the builtin types changes behavior.

## Unroll Loop

- Functions and classes defined in the body get a code object per copy, and comments in the body are repeated.
- Replacing `builtins.range` through `sys.modules` or `importlib` is not seen.

## Add Override Marker

- What a base class is, the source says: code that replaces a class, a metaclass or the marker while the program runs is not looked for, and neither is a metaclass that leaves out a member or a base class, or `_ignore_` of an `Enum`.
- A base class from outside the workspace and the standard library is not known, nor its metaclass, whose `__prepare__` could answer the name of the marker.
- Not seen are code outside the workspace that reads the attribute that `typing.override` sets, code that copies or lists all attributes of a function, and code that lists the names of a module or the loaded modules, or computes a name to look up in them.
- For a project that declares no version of Python, the version that is checked decides whether `typing` has the marker.
  Classifiers, `.python-version`, and the environments of tox are not read, and neither is a marker in another file that only a computed import or a third-party package gives.
- A file with the name of a module that `typing` or `typing_extensions` loads, such as `types.py`, counts only where it is certainly first on the import path: at the root, in `src`, next to a script that runs the file, or in a directory that code names exactly.
- A method under an `if` in the body of a class gets a marker only with the cursor on it.
- `typing_extensions` counts only where `[project]` in `pyproject.toml` lists it in `dependencies`, and never before Python 3.11, where the tool does not read that list.
  What importing it does is known from its source, not checked for the version that the project gets.
- The import that the other files have is not added to a file that may run as a script, unless its imports at the top need the same package, and not from a module that defines more than the marker.
  A module in no package gives its marker only to files next to it, and not where a `pyproject.toml`, `setup.py` or `setup.cfg` says what is installed.
- The new import of a module of the project can fail in a build that leaves out a single module of a package, or where a program outside the workspace runs a file of a package by its path.
  The module is taken to work on Python 3.5.0 and 3.5.1 too, which have no `typing.TYPE_CHECKING`.
- Whether a type checker accepts the marker is not checked; check against the version of Python that it is set to, since the members of the standard library differ.
  Methods that only the type checkers' declarations of the standard library have are refused.
- Stub files (`.pyi`) are not changed.

## Add Type Annotation

- Whether the type is right is not checked, nor whether an import of `typeImports` finds something.
- With `typeImports`, the names of the types exist only for type checkers, so code outside the workspace that evaluates the type fails with a `NameError`.
  The name must be new in the file: a function that imports `Order` itself is enough for a refusal (`type-import-name-taken`).
  Where the file does not import `TYPE_CHECKING` yet, it is added, which runs `typing` if nothing did before, and which code that lists or computes the names of the module sees.
- `__annotations__`, `inspect.signature`, `help`, and the source text show the type; that is refused only where the workspace may read it.
  Not seen are readers outside the workspace, such as documentation generators, pytest and its plugins, and code that finds a function by a computed name, by `eval` or `exec`, or through a frame.
  Such a reader can behave differently, or fail: `typing.get_type_hints` raises a `NameError` for a type that is imported only under `if TYPE_CHECKING:`.
- Code that deletes or replaces the name of a type is looked for only where the module that gets the type shows it, as `del Any` does.
  It is not looked for in other modules, nor where it goes through the globals of a function, a frame or a module, `setattr`, `delattr`, `exec`, `builtins`, `sys.modules`, `mock.patch`, `reload` or `gc`, as in `drop.__globals__.pop("Any")`.
  The `def` then fails with a `NameError`, but only where Python evaluates annotations: before Python 3.14, and without `from __future__ import annotations`.
- Code that replaces a mark of pytest, as `pytest.mark.skip = register` does, and reads the annotations is not looked for.
- With `allowAnnotationReaders`, a reader that you vouched for can do something else because of the type.
  A framework that certainly uses the types, such as click, attrs or pydantic, only gives the warning, and so does `singledispatch` that comes from a library.
  There is one warning for each place where a function is used as a value, which names one of the possible readers, and one for the first place where a library gets an object of its class: check the others yourself.
- Code that lists the names of a module can see the `__annotations__` that its first variable with a type adds.

## Change Type Annotation

- The limits of [Add Type Annotation](#add-type-annotation) hold for the new type and for the old one.
  Where the program deletes the name of the old type dynamically, its `def` fails before the change, and may not after it.
- For a variable of a class, code that gets the annotations from an object by a computed name is not looked for, as in `getattr(type(order), name)`.
- A type on several lines becomes one on one line.

## Change Comment and Remove Comment

- They prove that the program stays the same, not that the new text is true or that the old one was not needed.
- The warning `tool-may-read-comment` is only for the [comments that the tool knows](change-comment.md#comments-that-other-tools-read).
- A comment in an f-string that has `=` anywhere in its fields, or in a t-string, is refused.
- They do not wrap lines, and do not move a comment after code to a line of its own.

## The semantic model

- The tool refuses a file where its scope analysis and CPython's `symtable` disagree.
- Code nested too deeply for the interpreter that runs the tool is an error.
  Python 3.12 and 3.13 allow about 3,000 levels on Windows and 10,000 on Linux, and `a + b + c` nests one level for each `+`; later versions allow more.
- Imports are resolved from the workspace's paths alone: an installed package that shadows a workspace module, or a directory outside the workspace that PYTHONPATH names, is not seen.
- An import by a name that means nothing from the root, such as `import prices` for `app/prices.py`, may mean every file with that name below any directory.
  Every refactoring counts it as a use that it cannot change, and that may set a name of the module, subclass its classes, or give their objects to a library.
- Where the name already means a file at the root, or a module of Python, an import may mean another file only when something in the workspace puts that file first:
  - a script next to it that runs the import (a file with a relative import directly in the module is not taken for a script);
  - code that changes `sys.path`, `sys.meta_path` or `sys.path_hooks`, or calls `site` to add directories;
  - a `.pth` file, or any file that names PYTHONPATH, other than a [developer script](#references-outside-the-program);
  - pytest's setting `pythonpath`.

  Where a module name involved may then mean another file, Rename and Move Static Member refuse (`module-may-have-another-name`).
  Only `sys.path.insert` or `sys.path.append` of a directory computed from `__file__` with `os.path` and literals is resolved; any other change may put any directory of the workspace first, but is not taken to hide a module of Python.
- Move Static Member and Move to Module add an import of a module only when some file imports, not relatively, from the same import root and package, which shows that the name works, or, for Move to Module, when both files are in one directory that is not a package.
  They do not add one to a file of a package that may run as a script and imports nothing from its package.
  Nor to a file that, or whose package, some file imports by a shorter name (`from pricing import RATE` for `app/pricing.py`); this also holds for an import of the workspace that Move to Module copies into the target.
- Source files must be UTF-8.
