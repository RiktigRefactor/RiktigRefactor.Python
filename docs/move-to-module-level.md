# Move to Module Level

Moves a nested function that captures nothing to module level, before the top-level statement that contains it.
Its calls stay as they are, and now find it as a module global.
An extracted function can be moved out with this and then renamed.

It is refused when:

- The function is not defined exactly once inside another function.
- It uses a variable of an enclosing function (including itself), `super`, or `__class__`.
- Its `def` evaluates something (a decorator, type parameter, annotation, or non-constant default), or has a private name that the class mangles.
- It is used other than by calling it later in the block that defines it.
- The module already uses the name, a star import involves the module, or the name is a builtin, a dunder name, one that unittest looks up in a module, or a submodule name (any entry of the package's directory, or any name where the workspace mentions `__path__`).
- Code may use the name by its spelling.

The function's `__qualname__` loses its `<locals>` parts, and the module gains an attribute.
