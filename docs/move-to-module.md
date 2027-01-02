# Move to Module

Moves a module-level function to another module, and updates the imports of it and in it.
It is narrower than the specification's [Move Static Member](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/move-static-member.md).

## Imports

A file stops importing a module, or newly imports one, only when that cannot change what the program does: a standard module known to have no import effects, or a workspace module that only defines undecorated functions and classes, binds constants, and imports such modules, while no code reads `sys.modules`.

- The source keeps using the function through `from target import name`, written where the `def` was.
- A `from source import name` elsewhere changes to import from the target.
- The target gains each import of the source that the body uses, after its leading imports.

## Options

- `--create-target`: create the target next to the source, in its package.
  It is refused if that file or directory exists, any name it may be imported as is a standard or installed module or is named in the workspace, or the package's `__init__` uses the name.
- `--allow-import-changes`: make import changes even when a module's first import may do something, with the warning `import-change`; the program can run module code earlier, later, or not at all.
  Import cycles are still refused.

## What is refused

- A method, nested, decorated, annotated, or generic function, or non-constant defaults.
- A body that uses a global that its module defines (move that first, or pass it in), `globals`, `f_globals`, its frame, the file of a frame (`f_code`, `co_filename`), logging, or warnings, or creates functions or classes.
- A body using an import that the target cannot copy safely: the name is taken there, a relative import from another package, an import after the function or with effects, or one that leads back to the source, target, or a user.
- A body using a builtin that code may set, or a star import may bind, on either module.
- A use other than a call by a name that its file defines or imports, such as `module.name()`.
- A target that is missing (without `--create-target`), is a package, defines `__getattr__`, imports a user of the function, or uses the name.
- A module that may have another name, such as a script's directory or a pytest import root gives.
- A name that unittest looks up, dynamic access to the name, or any attribute or string spelled like it.
