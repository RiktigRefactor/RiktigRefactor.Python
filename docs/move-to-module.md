# Move to module

Moves a module-level function to another existing module and updates the imports of it.
It is a narrow version of the specification's [Move static member](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/move-static-member.md).

## Before

```python
# shop.py
import pricing


def total(prices):
    return sum(prices)


print(total([1, 2]))
```

## After

```python
# shop.py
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
- The target gains each import of the source that the body uses, written the same way (`from fractions import Fraction as Ratio`), after its docstring and leading imports, unless it already imports the name in the same way.

## Options

- `allowImportChanges` (`--allow-import-changes`): make the import changes the move needs even when the module's first import may do something, with the warning `import-change` for each.
  The program can then run a module's code earlier, later, or not at all.
  The other refusals, including import cycles, still apply.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- A method, nested function, or decorated, annotated, or generic function, or non-constant defaults.
- A body that uses a global that its module defines rather than imports (move that first, or pass it as a parameter); or that uses `globals`, logging, warnings, or creates functions or classes.
- A body that uses a name its module imports, when the target uses that name for something else, the import is relative and the target is in another package, the import comes after the function, the import may have effects, or the imported module imports, perhaps indirectly, the source, the target, or a user of the function.
- Any use of the function other than a call by a name that its file defines or imports, such as `module.name()`.
- A target that is a package, imports a user of the function, or already uses the name.
- A file that may import the source or the target by a shorter module name, such as `helpers` for `tests/helpers.py` when pytest makes `tests` an import root, in a way that reaches the name.
- Dynamic access to the name, and any attribute or string anywhere that is spelled like it.

## Command

```shell
riktig-py move-to-module --workspace . --file src/shop.py --at 5:5 --target pricing
```
