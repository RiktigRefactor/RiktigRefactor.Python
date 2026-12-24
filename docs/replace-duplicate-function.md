# Replace Duplicate Function

Retargets every call of a duplicated function to the function being kept, and deletes the duplicate.
It is a narrow version of the specification's [Replace Duplicate Method with Call](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/replace-duplicate-method.md).

## Before

```python
def area(width, height):
    return width * height


def size(width, height):
    return width * height


print(size(2, 3))
```

## After

```python
def area(width, height):
    return width * height


print(area(2, 3))
```

## Narrower than the specification

- Both functions are module-level functions of the same file, so `keep` in another file is refused.
- Their syntax trees are equal except for their own names, so parameters and locals must have the same names.
- The kept function comes first, with only definitions that run nothing between the two.

For a duplicated block, extract each copy with [Extract Non-capturing Lambda / IIFE](extract-iife.md), [move them to module level](move-to-module-level.md), and then use this.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.
Decorators, annotations, defaults that are not constants, bodies that define functions, classes, lambdas or generators, logging, a duplicate used as a value or from another file, comments that would be lost, dynamic access to either name, and any attribute or string anywhere that is spelled like the duplicate.
A public duplicate gives the warning [`visible-outside-workspace`](limitations.md#visible-outside-the-workspace).

## Command

```shell
riktig-py replace-duplicate-function --experimental --workspace . --file src/shapes.py --at 5:5 --keep-at 1:5
riktig-py replace-duplicate-function --experimental --workspace . --file src/shapes.py --selection-pattern 'def (size)\(' --keep-selection-pattern 'def (area)\('
```

The function to keep is a [further location](command-line.md#several-locations): `keep` in a protocol request.
