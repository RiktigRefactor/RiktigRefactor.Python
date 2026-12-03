# Move static member

Moves a `@staticmethod` or a class attribute assigned once to a literal from one closed class to another, and rewrites each `Source.name` to `Target.name`.
It follows the specification's [Move static member](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/move-static-member.md).

## Scope

Both classes are at the top level of a file, and have no bases, keywords, or decorators.
The target may be in another module of the workspace; in the same file, it must be defined before the source.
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

- `target`: the class to move to, as `Pricing` (in the same file) or `module.Pricing`, where `module` is the module name of this file or of another file of the workspace.
- `createTarget` (`--create-target`): create the module of `target` next to the source file, with a new class that holds the member.
  The module is named and placed by the same rules as [Move to module](move-to-module.md).
  If the module exists but the class does not, the tool refuses.
- `allowImportChanges` (`--allow-import-changes`): make an import that may run code earlier or at all, and report an `import-change` warning for each.
- `widenAccessibility`: accepted, and has no effect, because Python has no enforced accessibility.

## Imports

When the target is in another module, each use `Source.name` anywhere in the workspace becomes `Target.name`, where `Source` may be reached through a from-import or an alias.
Each file other than the target module that uses the member gets `from module import Target` after its docstring and `__future__` imports, unless it already has that import before its first use.
A user that already imports the target module, in any form, gains no new run of its code, so it needs no option.

Adding an import of a module that may run code is refused with `new-import-needed`, unless `allowImportChanges` allows it.
A module is free of effects when it holds only undecorated definitions, constant assignments, and imports of such modules.
The `@staticmethod` decorator counts as running code, so moving a static method into an existing module, or into a module that `createTarget` creates, needs `allowImportChanges`; moving a literal attribute into a module with no effects does not.
The option does not lift the other refusals below.

These are always refused:

- `import-cycle`: the target module imports, perhaps indirectly, a file that would gain the import.
- `re-export-possible`: a star import of the source or target module, or `__all__` in either.
- `module-may-have-another-name`: a file may import either module by another name.
- A use before the target class is defined in the target file.
- A file that already uses the target class's name for something else.
- A static method that uses a name other than a builtin or its own locals, such as a global of the source module.
- A use through the module, such as `mod.Source.name`.

## Why each use keeps its behavior

- Every use of the name in the workspace is `Source.name`, in any file; `self.name` and `obj.name` are refused, because they might find an instance's or a subclass's attribute.
- A use is not inside an f-string, and is not in a scope that binds the target's name.
- Both classes are closed, as for [Convert to instance method](convert-to-instance-method.md), and no other class body binds the name.
- An attribute's value is a literal, so evaluating it later or in another class changes nothing.
- A static method has no annotation or non-constant default and does not use `super`, `__class__`, `global`, or private names; its other names mean the same in the target because both classes are at module level.
- `staticmethod` is the builtin, and no code may use the name by its spelling, such as `getattr(Source, "name")`.
- A method with no decorator is refused: it takes a receiver, so use [Make method static](make-method-static.md) first.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- `not-a-static-member`, `target-not-usable`, `target-module-not-usable`, `member-name-taken`, `reference-not-movable`, `member-not-movable`, `class-not-closed`, `dynamic-access-possible`, `staticmethod-not-builtin`, `new-import-needed`, `import-cycle`, `re-export-possible`, and `module-may-have-another-name`.

## Command

```shell
riktig-py move-static-member --workspace . --file src/order.py --at 6:9 --target Pricing
riktig-py move-static-member --workspace . --file src/order.py --at 6:9 --target pricing.Pricing --create-target --allow-import-changes
```
