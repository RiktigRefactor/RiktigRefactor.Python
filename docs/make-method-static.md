# Make Method Static

Turns an undecorated method of a closed class into a `@staticmethod` that takes its receiver as an ordinary first parameter, so `self.m(args)` becomes `Class.m(self, args)`.
The cursor is on the `def`, or on a `self.method` call.
It is the inverse of [Convert to Instance Method](convert-to-instance-method.md).
[Move to Module](move-to-module.md) or [Move to Module Level](move-to-module-level.md) can then take the function out of the class.

`--receiver-name` names the new parameter; the default is the class name in snake_case.

## What is refused

`Class.m(self, args)` does what `self.m(args)` did only if `self` is an instance of exactly that class, so it is refused unless:

- Every use of the name is a call `self.m(...)` in the file, where `self` is the never-rebound first parameter of an undecorated method of the class; the arguments bind without error or unpacking.
- The class is [closed](convert-to-instance-method.md), and no code may reach it without its name (`runpy`, `module_from_spec`, `__subclasses__`).
- The method is defined once in a top-level class, has no decorator, is not special, has a positional receiver, is not used as a value, and uses no `super` or `__class__`.
- The new receiver name is free, and the receiver is not used inside an f-string or template string.
- No scope around a call hides the class name, the class name is not private, `staticmethod` is the builtin, and no code may use the method name by its spelling.
- No call has a keyword named like the receiver, parentheses around its first argument, or a comment or line break before the method name.
