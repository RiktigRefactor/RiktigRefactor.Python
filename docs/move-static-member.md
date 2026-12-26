# Move Static Member

Moves a `@staticmethod` or a class attribute assigned once to a constant from one closed class to another, and rewrites each `Source.name` to `Target.name`.
It follows the specification's [Move Static Member](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/move-static-member.md).

## Scope

Both classes are at the top level of a file, and have no bases, keywords, or decorators.
The target may be in another module of the workspace; in the same file, it must be defined before the source.
Module-level functions cannot move into a class here; use [Move to Module](move-to-module.md) for module-level functions.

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
  The module is named and placed by the same rules as [Move to Module](move-to-module.md).
  If the module exists but the class does not, the tool refuses.
- `allowImportChanges` (`--allow-import-changes`): make an import that may run code earlier or at all, and report an `import-change` warning for each.
- `allowOpenClass` (`--allow-open-class`): move the member even if [a library gets one of the classes or an object of it](#objects-that-a-library-gets), with an `open-class` warning; the program can behave differently.
- `widenAccessibility`: accepted, and has no effect, because Python has no enforced accessibility.

## Imports

When the target is in another module, each use `Source.name` anywhere in the workspace becomes `Target.name`, where `Source` may be reached through a from-import or an alias.
Each file other than the target module that uses the member gets `from module import Target`, unless it already has that import before its first use.
Where the file imports the target module at module level before its first use, in any form, the new import goes next to that one and runs nothing new, so it needs no option.
Otherwise it goes after the docstring and `__future__` imports.

Adding an import of a module that may run code is refused with `new-import-needed`, unless `allowImportChanges` allows it.
A module is free of effects when it holds only undecorated definitions, constant assignments, and imports of such modules.
The `@staticmethod` decorator counts as running code, so moving a static method into an existing module, or into a module that `createTarget` creates, needs `allowImportChanges`; moving a constant attribute into a module with no effects does not.
The option does not lift the other refusals below.

These are always refused:

- `import-cycle`: the target module imports, perhaps indirectly, a file that would gain the import, or it imports itself through other modules, so that a new import of it can change which module of the cycle runs first.
- `re-export-possible`: a star import of the source or target module, or of a file that would gain the import, or `__all__` in either module.
- A target module that defines `__getattr__`, a lazy import of either module or that binds either class, and a file that names `__lazy_modules__` or `sys.set_lazy_imports`.
- A new import of a submodule, such as `shop.pricing`, that would bind `pricing` in `shop` where `shop/__init__.py` uses that name for something else, or where a star import of `shop` would then take it.
- An attribute that can change, where the source module may run both as the script and as an imported module.
- A target class with a private name, such as `__Limits`, for a use inside a class, where Python reads another name (`reference-not-movable`).
- `module-may-have-another-name`: a file may import either module by another name, or an import may mean either module or another file of the same name, which is next to a script or in a directory that a change to the import path may put first.
- A use before the target class is defined in the target file.
- A file that already uses the target class's name for something else, or on whose module other code sets that name or looks for it with `hasattr` and the like.
- A file where other code may replace the imported source class (`user.Source = fake`, `mock.patch("user.Source")`).
- A static method that uses a builtin, when a star import or code elsewhere may give the source or the target module a global of that name, as `module.len = fake` and `mock.patch("module.len")` do.
- A member that uses a builtin, or has an import or a class statement, which look up `__import__` and `__build_class__`, when either module binds `__builtins__` or code may set it there: that module looks up every builtin in what it binds.
- A static method that uses a name other than a builtin or its own locals, such as a global of the source module.
- A use through the module, such as `mod.Source.name`.

## Objects that a library gets

A library can look for any attribute by name on an object that it gets, as `csv.writer(out, dialect=Semicolons())` looks for `delimiter`.
So the move is refused with `class-not-closed` when code outside the workspace visibly gets the source or target class, or an object of it:

- as an argument of a function, class, or method that is not proven to be in the workspace;
- by an assignment to an attribute or an element of an object from a library, as in `function.argtypes = [Semicolons]` and `sys.meta_path.insert(0, Finder())`;
- as the return value of a function that a library gets or decorates;
- as an attribute of a class that has a base class or a decorator from a library.

The tool follows the class and its objects through variables, parameters, return values, containers, and attributes, in all files.
It follows an attribute by its name alone, so it also refuses where another object has an attribute of that name.
Some functions of the standard library, such as those of `collections`, `functools`, and `json`, can get the objects, unless they may look up the name of the member.
[A table](../src/riktigrefactor/names_looked_up.py) holds the names that each looks up, such as `insert` for `bisect.insort`.
The same holds for the methods of containers and loggers, and for the `assert` methods of a test.
A test class may keep the objects in its attributes.
Names that Python itself looks up, such as `keys` for `**x` and `write` for `print(file=x)`, are refused on every object.
So is a name that an entry point or a logging configuration mentions as a word together with the first part of the name of its module, such as `run` for `pkg.cli:App.run` (see the [limitations](limitations.md) for the files that are read).
So are names that a type looks for in `isinstance`, `issubclass`, or a class pattern, where the workspace mentions that type: `aclose` for `AsyncGenerator`, `name` for `Traversable`, and the members of its own runtime-checkable protocols.
`get` is refused where the workspace has a mapping pattern, which calls it, and may register a class as a mapping.
An object that `isinstance` or a class pattern compares with a type of another package counts as given to a library.
The tests derive the table from the source of the standard library and from running the calls, so a new version of Python that looks up more makes them fail.

`allowOpenClass` lifts this refusal and no other.

## Why behavior is preserved

This is the specification's [safety argument](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/move-static-member.md#safety-argument) for Python.
The member may be only one of these, and its syntax, its value, and the statements of both class bodies must be on an [allow-list](../src/riktigrefactor/move_static_member_allow_list.py), each with its reason:

- a function decorated with only the builtin `@staticmethod`;
- one `name = constant`: a number, also with a sign, a string, bytes, `True`, `False`, `None`, `...`, or a tuple of these.

1. *Same references.*
   Every use is `Source.name`, no subclass or instance can find another member, no library visibly gets either class or an object of it, and nothing rebinds or deletes either class, so each use found the member and still does.
   After the edit, the tool compares each name in the moved member with what it meant before, and checks that each rewritten use and each new import is the target class.
1. *Same initialization.*
   A constant can be evaluated at any time, and `staticmethod` only wraps the function.
   A file gains an import only next to one that already runs the target module, or where running that module does nothing observable.
   A use that could run before the source class exists, which fails now and would not after the move, is refused.
1. *Same role.*
   Members that Python or unittest look up by name do not move, and no string becomes a docstring.
1. *Same context.*
   Both classes are at module level, where a method sees only globals and builtins, and those are the same in the target's module, or the tool refuses.

*Assumptions:* the workspace is the whole program; nothing depends on [what a program can observe about itself](limitations.md#what-a-program-can-observe-about-itself), such as `__qualname__` and lists of members; a name that is put together at run time does not name the member or its classes.
[hazards.md](hazards.md) answers each hazard, with test cases.

In detail:

- Every use of the name in the workspace is `Source.name`, in any file; `self.name` and `obj.name` are refused, because they might find an instance's or a subclass's attribute.
- A use is not inside an f-string, is not in a scope that binds the target's name, and is not in a class body whose metaclass may have `__prepare__`.
- Both classes are closed, as for [Convert to Instance Method](convert-to-instance-method.md), have no type parameters, and are never deleted, and no other class body binds the name.
- The target class does not read the name in its own scope: in its body, a decorator, a default, or an annotation, which Python evaluates when it is read.
- A file gains an import of the target only when some other import, not a relative one, shows that the target's module name works.
- No file that has either class under its name, or would import the target, has a star import that may bind that name: the module must be in the workspace and have no such global.
- An attribute's value is a constant, so evaluating it later or in another class changes nothing.
- A static method has no annotation or non-constant default and does not use `super`, `__class__`, `global`, or private names; its other names mean the same in the target because both classes are at module level.
- `staticmethod` is the builtin, and no code may use the name by its spelling, such as `getattr(Source, "name")`, or name the member or either class in a string, such as `mock.patch("lib.Source.name")`.
- A method with no decorator is refused: it takes a receiver, so use [Make Method Static](make-method-static.md) first.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- `not-a-static-member`, `target-not-usable`, `target-module-not-usable`, `member-name-taken`, `reference-not-movable`, `member-not-movable`, `class-not-closed`, `dynamic-access-possible`, `string-names-symbol` (a string that is used as a type names the member), `staticmethod-not-builtin`, `new-import-needed`, `import-cycle`, `re-export-possible`, `syntax-not-supported`, and `module-may-have-another-name`.

## Command

```shell
riktig-py move-static-member --workspace . --file src/order.py --at 6:9 --target Pricing
riktig-py move-static-member --workspace . --file src/order.py --at 6:9 --target pricing.Pricing --create-target --allow-import-changes
```
