# Move static member

Moves a `@staticmethod` or a class attribute assigned once to a literal from one closed class to another, and rewrites each `Source.name` to `Target.name`.
It follows the specification's [Move static member](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/move-static-member.md).

## Scope

Both classes are at the top level of the same file, have no bases, keywords, or decorators, and the target is defined before the source.
Moving between files is not supported.
Module-level functions cannot move into a class here; use [Move to module](move-to-module.md) for module-level functions.

## Before

```python
class Pricing:
    RATE = 2


class Order:
    @staticmethod
    def discount(amount):
        return amount - 1

    def total(self, qty):
        return Order.discount(qty)
```

## After

```python
class Pricing:
    RATE = 2

    @staticmethod
    def discount(amount):
        return amount - 1


class Order:
    def total(self, qty):
        return Pricing.discount(qty)
```

The cursor is on the name in the `def` or the assignment, or on a `Source.name` use.

## The options

- `target`: the class to move to, as `Pricing` or `module.Pricing`, where `module` is the module name of this file.
- `createTarget`, `widenAccessibility`, and `allowImportChanges`: not supported; the tool rejects them when true.

## Why each use keeps its behavior

- Every use of the name in the workspace is `Source.name` in this file; `self.name`, `obj.name`, and uses in other files are refused, because they might find an instance's or a subclass's attribute.
- A use is not inside an f-string, and is not in a scope that binds the target's name.
- Both classes are closed, as for [Convert to instance method](convert-to-instance-method.md), and no other class body binds the name.
- An attribute's value is a literal, so evaluating it later or in another class changes nothing.
- A static method has no annotation or non-constant default and does not use `super`, `__class__`, `global`, or private names; its other names mean the same in the target because both classes are at module level.
- `staticmethod` is the builtin, and no code may use the name by its spelling, such as `getattr(Source, "name")`.
- A method with no decorator is refused: it takes a receiver, so use [Make method static](make-method-static.md) first.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- `not-a-static-member`, `target-not-usable`, `member-name-taken`, `reference-not-movable`, `member-not-movable`, `class-not-closed`, `dynamic-access-possible`, and `staticmethod-not-builtin`.

## Command

```shell
riktig-py move-static-member --workspace . --file src/order.py --at 6:9 --target Pricing
```
