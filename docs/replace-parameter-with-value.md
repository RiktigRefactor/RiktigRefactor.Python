# Replace Parameter with Value

When every call of a function passes the same literal for a parameter, assigns that literal to the name first in the body (after the docstring), and removes the parameter and the arguments.
The cursor is on the parameter, in the `def` or in the body.
[Inline Variable](inline-variable.md) can then replace the reads with the literal.

It accepts:

- A parameter without default of a `def` without `*args` or `**kwargs`.
- A function whose every call can be found, as for Rename of a parameter: not a method or decorated, bound once, used only by calling it, or in `inspect.signature(f)` and `f.__name__`, which [cannot call it](limitations.md#replace-parameter-with-value), and not reachable by its spelling.
- Calls that bind exactly, without unpacking, and all pass the parameter the same immutable literal, of the same type and value.
  A variable is refused even when it always holds the literal.

Also refused: a function that is never called, a removal that would leave a lone `*` or `/`, a backslash or parentheses around the argument, a body on the `def` line, and code that may use the parameter by its spelling.

After the edits, the tool re-parses, compiles, runs the re-binding check, and checks that the syntax trees changed only in the parameter, the arguments, and the new assignment.
