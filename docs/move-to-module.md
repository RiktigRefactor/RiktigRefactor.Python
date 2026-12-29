# Move to Module

Moves a module-level function to another module, which it can create, and updates the imports of it and in it.
It is a narrow version of the specification's [Move Static Member](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/move-static-member.md).

## Before

**`shop.py`:**

```python
import pricing


def total(prices):
    return sum(prices)


print(total([1, 2]))
```

## After

**`shop.py`:**

```python
import pricing


from pricing import total


print(total([1, 2]))
```

`pricing.py` gains the function at its end.

## Imports

A file stops importing a module, or gains an import of a module that it does not already import only when the specification's rules show that the import cannot change what the program does.
Such a module is a standard module known to have no import effects (`json`, `math`, `fractions`, and others), or a workspace module whose first import, and its packages', only defines undecorated functions and classes, binds constants, and imports such modules; and no code reads `sys.modules`.

- The source module keeps using the function through `from target import name`, written where the `def` was; it must already import the target above it, or the target, as it will be after the move, must be such a module.
- A `from source import name` elsewhere is changed to import from the target, under the same rule; if that file no longer imports the source, the source, as it will be after the move, must be such a module.
- A name that the source imports from the target, under the same name, is the target's own global there and needs no import.
- The target gains each import of the source that the body uses, written the same way (`from fractions import Fraction as Ratio`), after its docstring and leading imports, unless it already imports the name in the same way.

## Options

- `createTarget` (`--create-target`): when the target does not exist, create it as a new file next to the source file, so it must be in the source's package.
  It is refused if that file or a directory with its name exists, or if any name the new file may be imported as (`pricing`, and `helpers` for `tests/helpers.py` when `tests` is an import root) is a standard or installed module, or is named by an import or a string in the workspace, since the new file could hide it; or if the package's `__init__` uses the name.
  The new module holds the copied imports and the function, so importing it does nothing observable when those imports do not.

- `allowImportChanges` (`--allow-import-changes`): make the import changes the move needs even when the module's first import may do something, with the warning `import-change` for each.
  The program can then run a module's code earlier, later, or not at all.
  The other refusals, including import cycles, still apply.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- A method, nested function, or decorated, annotated, or generic function, or non-constant defaults.
- A body that uses a global that its module defines rather than imports (move that first, or pass it as a parameter); or that uses `globals`, `f_globals`, its own frame (`sys._getframe`, `traceback.extract_stack`), logging, warnings, or creates functions or classes.
- A body that uses a name its module imports, when the target uses that name for something else, the import is relative and the target is in another package, the import comes after the function, the import may have effects, or the imported module imports, perhaps indirectly, the source, the target, or a user of the function.
- A body that uses a builtin whose name code may set on either module, as `mock.patch("shop.open")` and `shop.open = ...` do, or that a star import may bind there (`body-depends-on-its-module`).
- A file that would import the target by a name that may not work there, because no file shows that it can be imported by that name, or because the file is in a package and may run as a script, whose import root is its own directory (`module-may-have-another-name`).
- Any use of the function other than a call by a name that its file defines or imports, such as `module.name()`.
- A target that does not exist (without `createTarget`), is a package, defines `__getattr__` (which `from target import name` calls for `__path__`), imports a user of the function, or already uses the name.
- A function whose name unittest looks up in a module, such as `setUpModule`, which would stop running in the source and start in the target.
- A file that may import the source or the target by a shorter module name, such as `helpers` for `tests/helpers.py` when pytest makes `tests` an import root, in a way that reaches the name.
- Dynamic access to the name, and any attribute or string anywhere that is spelled like it.

## Command

```shell
riktig-py move-to-module --experimental --workspace . --file src/shop.py --at 5:5 --target pricing
```
