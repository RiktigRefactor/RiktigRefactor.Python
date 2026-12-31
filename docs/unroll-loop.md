# Unroll Loop

Replaces a `for` loop over literal values with one copy of its body per value, each after an assignment of that value to the loop variable.
The cursor is on the loop's header.
[Simplify Constant Condition](simplify-constant-condition.md) can then remove branches, once the variable is inlined.

The variable is assigned, not substituted: it keeps its last value after the loop, and functions made in the body still see one variable.
An `else` body follows the last copy.

The loop must be a `for` (not `async for`) with a single name as target, over the builtin `range` with int literals, or a tuple or list display of literals, and run 1 to 10 times.
It is also refused when:

- `range` might not be the builtin: the program binds it, the loop is in a class body, the module has a star import, a submodule is named `range`, the workspace uses `builtins`, a string may name it, or code sets globals by spelling or computed name.
- A `break` or `continue` belongs to the loop.
- The body has a `global` or `nonlocal` declaration, or, outside a function, an annotated assignment.
- The loop, its header, or `else:` shares a line, or the body's indentation does not extend the loop's.
