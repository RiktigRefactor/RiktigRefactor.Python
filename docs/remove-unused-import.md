# Remove Unused Import

Deletes one name from an import statement, or the statement when it imports only that name.
The import can be directly in the module, in the body of `if TYPE_CHECKING:` directly in the module, or anywhere in a function.
The specification has no page for this refactoring yet.

## Where the import is

- Directly in the module: the checks below.
- In `if TYPE_CHECKING:` (`TYPE_CHECKING` or `typing.TYPE_CHECKING` from `typing`), directly in the module: the body never runs, so only the name's uses are checked, and the `if` is removed with its last import.
  Refused if anything in the workspace may set `typing.TYPE_CHECKING`.
- In a function, in any block other than a class body: the import runs at each call; the statements directly in the module before the function's own, and those before the import in its block, count as having run.
  A name local to the function is looked for only in the function.
  Refused if the import is alone in its block.

## Before

```python
from dataclasses import dataclass, field


@dataclass
class Point:
    x: int
```

## After

```python
from dataclasses import dataclass


@dataclass
class Point:
    x: int
```

## When not importing cannot be observed

A from-import of a workspace module that defines `__getattr__` is refused, since the import calls it for `__path__`, unless the statement imports another name too.
An import can run a module, which can do anything, so one of these must hold:

- An earlier import statement directly in the module imports the same name from the same module, or, for `import m`, loads `m`.
- The statement imports other names from the same workspace module, or an earlier statement loads that module, and the module always defines the removed name and it is not a submodule.
- The module is in a short list of standard library modules whose import does nothing observable (such as `ast`, `dataclasses`, `json`, and `re`), and no workspace file shadows it.
  Some of them load a submodule of another package, in some versions of Python: `typing` loads `collections.abc`, and `pathlib` loads `urllib.parse`.
  So the removal is refused when a file reads such a submodule as an attribute, as `collections.abc.Mapping`, without an import of the submodule directly in the module before it.
- Where the workspace reads `sys.modules`, which can unload a module so that importing it runs it again, the first two hold only for standard library modules from the short list.
- The module is a workspace module that is free of import effects, and so are the packages that hold it, nothing in the workspace reads `sys.modules`, and nothing reads an attribute named like the module or a package between it and the top (which loading it sets), also with `hasattr(shop, "pricing")` and the like, or as a plain name in the package's `__init__.py`.
  Free of import effects means that each statement directly in the module is one of these, so that running it cannot do anything or raise:
  - a docstring or `pass`;
  - an import of a standard library module from the short list, or of a workspace module that is itself free of import effects, without a cycle back, of names that the module always defines;
  - a `def` without decorators whose defaults are literals or names bound before it, and whose annotations are those or builtin types such as `list[int]` and `int | None` (any annotation under `from __future__ import annotations`);
  - a `class` without decorators, keywords, or type parameters, whose bases are classes of the module defined the same way (without `__init_subclass__`) and whose body holds only such definitions and assignments;
    it assigns no special name but `__doc__`, `__hash__`, `__match_args__`, `__module__`, and `__slots__`, the slots are literal names, and Python can create a class with these bases, slots, and names;
  - an assignment of a literal (numbers, strings, and lists, tuples, sets, and dicts of them) or of a name bound before it to a name;
  - `if TYPE_CHECKING:` (from `typing`), whose body does not run, with an `else` of such statements, when nothing in the workspace sets `typing.TYPE_CHECKING`.

## Code that uses names by their spelling

Code that may use the name by its spelling, such as `eval`, `globals()`, or `sys.modules`, is refused unless it cannot reach the name:

- `eval`, `exec`, or `compile` given a string literal whose code imports nothing, does not spell the name (as a name, an attribute, or a word in a string), and spells none of the functions and attributes that reach names by text (`getattr`, `globals`, `__dict__`, `__import__`, frames, and the like).
- `importlib.import_module` given a literal absolute module name other than the module's, a package that holds it, or `__main__`.
- `importlib.import_module` with any other name, `__import__`, or `sys.modules`, when no code in the workspace spells the name as an attribute or a string, and none reads a namespace whole (`__dict__`, `__globals__`, `f_globals`, `vars`, `dir`, or `inspect.getmembers`).

A name computed at run time and given to `getattr` is not seen; see [limitations.md](limitations.md).

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The import is in a class body, or in a block directly in the module other than `if TYPE_CHECKING:` (such as `try`), or is `from __future__`.
- The name is used, or spelled by a string such as an `__all__` entry or a string annotation, or the file is an `__init__.py`.
- Another file imports the module and reads an attribute with that name.
- Another file imports the name, or `*`, from a module that may be this one when a directory above it is an import root, as pytest makes the directory of a test file: `tests/helpers.py` may be imported as `helpers`.
- The only import of a third-party module, or of a workspace module that is not free of import effects.
- Removing the import would leave its block empty, other than `if TYPE_CHECKING:`.
- Code may use the name by its spelling, as described below.

Code outside the workspace that imports the name through this module is not seen.
pytest may find an imported test, hook or fixture by its name: the import is removed, with the warning `framework-may-use`.

## Excluding separate programs

The option `exclude` (`--exclude PATH` on the command line, repeatable) lists files and directories, relative to the workspace root, that hold separate programs, such as test fixtures that a test runs in another process.
Their code is not analyzed, so their `exec` or `sys.modules` does not block the removal.
That they are separate is the caller's assertion; the tool checks only that none of them imports a module of the workspace, and refuses (`excluded-file-imports-workspace`) if one does.

## Command

```shell
riktig-py remove-unused-import --experimental --workspace . --file src/order.py --at 1:25
riktig-py remove-unused-import --experimental --workspace . --file src/order.py --at 1:25 --exclude tests/fixtures
```
