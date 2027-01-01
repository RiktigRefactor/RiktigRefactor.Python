# Remove Unused Import

Deletes one name from an import statement, or the statement when it imports only that name.
The import is directly in the module, in `if TYPE_CHECKING:` there, or in a function.

- Under `TYPE_CHECKING` (from `typing`, which nothing in the workspace sets) the body never runs, so only the name's uses are checked, and an emptied `if` goes.
- In a function, the import may not be alone in its block.

## When not importing cannot be observed

An import can run code, so one of these must hold:

- An earlier statement in the module imports the same name from the same module, or loads `m` for `import m`.
- The statement, or an earlier one, loads the same workspace module anyway, which always defines the name, and it is not a submodule.
- The module is one of a short list of standard modules whose import does nothing observable (such as `dataclasses`, `json`, `re`), and no file shadows it.
  Not when a file reads a submodule that such a module loads, such as `collections.abc` for `typing`, without importing it.
- The module and its packages are workspace modules free of import effects (their statements cannot do anything or raise), and nothing reads `sys.modules` or the attribute that loading it sets.

Where the workspace reads `sys.modules`, only listed standard modules pass the first two.
A from-import of a module with `__getattr__` is refused unless the statement imports another name too.

## What is refused

- The import is in a class body, in another block of the module (such as `try`), or is from `__future__`.
- The name is used or spelled in a string, such as in `__all__` or an annotation, or the file is an `__init__.py`.
- Another file imports the name or `*` from this module, or reads it as an attribute.
- Removing it would empty a block.
- Code may use the name by its spelling: `eval` and `exec` unless given a literal that cannot reach it, `importlib.import_module`, `__import__`, or `sys.modules` unless no code spells the name or reads a whole namespace.
  A name computed for `getattr` is [not seen](limitations.md).

Code outside the workspace that imports the name through this module is not seen.
A name that pytest may find is removed with the warning `framework-may-use`.

`--exclude PATH` (repeatable) skips separate programs, such as test fixtures; you assert that they are separate, and the tool checks only that they import nothing of the workspace.
