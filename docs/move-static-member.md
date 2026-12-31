# Move Static Member

Moves a `@staticmethod`, or a class attribute assigned once to a constant, from one closed class to another, and rewrites each `Source.name` to `Target.name`.
Both classes are at the top level, without bases, keywords, or decorators; in one file the target comes first.
Move a module-level function with [Move to Module](move-to-module.md).

## Options

- `--target`: `Pricing`, or `module.Pricing`.
- `--create-target`: create the module and class, as [Move to Module](move-to-module.md) does; an existing module without the class is refused.
- `--allow-import-changes`: allow an import that may run code, with the warning `import-change`.
- `--allow-open-class`: move even if [a library gets a class or object](#objects-that-a-library-gets), with the warning `open-class`; behavior can change.

`widenAccessibility` is accepted and has no effect.

## Imports

Each other file that uses the member gets `from module import Target`, next to an import of that module if it has one.
Otherwise the import must run nothing: a module with only undecorated definitions, constant assignments, and such imports.
`@staticmethod` counts as running code, so moving a static method into another module needs `--allow-import-changes`.

Always refused:

- An import cycle that could change which module runs first.
- A star import of either module or a file that would gain the import, `__all__` or `__getattr__` in them, or a lazy import.
- A new submodule attribute that collides with a name in the package.
- A module that may have another name.
- An attribute that can change, where the source may run both as script and module.
- A private target class name used inside a class.
- A use before the target class is defined, a name collision with the target class, or code that replaces or looks for these names.
- A static method or member whose builtins could mean something else in the target, or that uses another global.
- A use through the module, such as `mod.Source.name`.

## Objects that a library gets

A library can look any attribute up on an object that it gets, as `csv.writer(out, dialect=Semicolons())` looks for `delimiter`.
So the move is refused when code outside the workspace visibly gets either class or an object: as an argument, by assignment to a library object, as a return value to a library, or in a class with a library base or decorator.
The tool follows them through variables, returns, containers, and attributes (by name alone).
Standard functions that only look up [known names](../src/riktigrefactor/names_looked_up.py), derived by tests, are accepted.
Also refused are names that Python, `isinstance` protocols, mapping patterns, entry points, or logging configuration look up.

## Why behavior is preserved

This is the specification's [safety argument](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/move-static-member.md#safety-argument).
The member is a `@staticmethod` function or `name = constant`, on an [allow-list](../src/riktigrefactor/move_static_member_allow_list.py).

1. *Same references.*
   Every use in the workspace is `Source.name`, no subclass, instance, or library can find another, and nothing rebinds the classes. `self.name` and `obj.name` are refused.
1. *Same initialization.*
   A constant can be evaluated at any time, and `staticmethod` only wraps; no import runs anything observable.
1. *Same role.*
   Names that Python or unittest look up do not move, and no string becomes a docstring.
1. *Same context.*
   Both classes are at module level, so globals and builtins mean the same, or the tool refuses.
   The method has no annotation, non-constant default, `super`, `__class__`, `global`, or private name.

*Assumptions:* the workspace is the whole program; nothing depends on [what a program can observe about itself](limitations.md#what-a-program-can-observe-about-itself), and no computed string names the member or classes.
[hazards.md](hazards.md) answers each hazard, with test cases.

A method without a decorator takes a receiver: use [Make Method Static](make-method-static.md) first.
