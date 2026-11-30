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

As the specification requires for Python, no import is removed and no file imports a module that it did not import before.

- The source module keeps using the function through `from target import name`, written where the `def` was; it must already import the target above it.
- A `from source import name` elsewhere is changed to import from the target, when that file already imports the target above it and still imports the source.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- A method, nested function, or decorated, annotated, or generic function, or non-constant defaults.
- A body that uses a global of its module, except an import that the target also makes in the same way; or that uses `globals`, logging, warnings, or creates functions or classes.
- Any use of the function other than a call by a name that its file defines or imports, such as `module.name()`.
- A target that is a package, imports a user of the function, or already uses the name.
- A file that may import the source or the target by a shorter module name, such as `helpers` for `tests/helpers.py` when pytest makes `tests` an import root, in a way that reaches the name.
- Dynamic access to the name, and any attribute or string anywhere that is spelled like it.

## Command

```shell
riktig-py move-to-module --workspace . --file src/shop.py --at 5:5 --target pricing
```
