# Remove unused import

Deletes one name from an import statement, or the statement when it imports only that name.
The specification has no page for this refactoring yet.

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

An import can run a module, which can do anything, so one of these must hold:

- An earlier import statement directly in the module imports the same name from the same module, or, for `import m`, loads `m`.
- The statement imports other names from the same workspace module, or an earlier statement loads that module, and the module always defines the removed name and it is not a submodule.
- The module is in a short list of standard library modules whose import does nothing observable (such as `ast`, `dataclasses`, `json`, and `re`), and no workspace file shadows it.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The import is not directly in the module (inside a function, `if`, or `try`), or is `from __future__`.
- The name is used, or spelled by a string such as an `__all__` entry or a string annotation, or the file is an `__init__.py`.
- Another file imports the module and reads an attribute with that name.
- The only import of a workspace module or third-party module.
- Removing the name would remove a comment.
- Code may use the name by its spelling.

Code outside the workspace that imports the name through this module is not seen.

## Command

```shell
riktig-py remove-unused-import --workspace . --file src/order.py --at 1:25
```
