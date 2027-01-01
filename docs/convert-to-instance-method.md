# Convert to Instance Method

Turns a module-level function into a method of the class whose `self` every call passes first: the function moves to the end of the class body, and `f(self, a)` becomes `self.f(a)`.
The receiver keeps its name; use Rename to call it `self`.
It is the inverse of [Move to Module Level](move-to-module-level.md); run that first on a function nested in a method.

`--receiver` (required) names the first positional parameter, which has no default.
`--allow-open-class` converts even if the class is used other than by calling it, with the warning `open-class`; the result can change behavior.

## What is refused

`self.f(a)` does what `f(self, a)` did only if looking up `f` on `self` finds the new method, so it is refused unless:

- The function is a `def` (not `async`) at the top level, called at least once, and every use is a call in the same file whose first argument is `self` of a method of one class.
  `self` is the never-rebound first parameter of an undecorated method, not `__new__`, `__init_subclass__` or `__class_getitem__`, and the method is not used as a value in the class body.
- No call unpacks arguments, fails to bind, is in an f-string or template string, or has parentheses around the receiver.
- The definition means the same in a class body: no decorator, annotation, type parameter, non-constant default, private name, `super`, or `__class__`.
- The class is closed: defined once at module level, before the function, with no base, keyword, decorator, or `__getattribute__`, and used only by calling it.
- The name is not a dunder, bound in a class body, used as an attribute, or matched by a class pattern, and no code may use it by its spelling.
- No code in the workspace can reach a class or function by reflection (`type`, `vars`, `eval`, `exec`, `compile`, `.__class__`, `.__func__`, `.__dict__`, attribute hooks, or `getattr` with a computed name).

The method's `__qualname__` becomes `Class.f`, and the module loses the attribute `f`.
