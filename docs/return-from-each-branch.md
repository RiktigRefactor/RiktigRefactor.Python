# Return from Each Branch

Replaces `name = value` at the end of each branch of an `if` statement with `return value`, when the statement right after the `if` is `return name`, and deletes that `return`.
The cursor can be on the name in `return name` or on the target of one of the last assignments.
A branch may also end with another such `if`, or with `return` or `raise`, which stays.
Earlier assignments to the name stay; [Inline Variable](inline-variable.md) or [Remove Dead Assignment](remove-dead-assignment.md) can remove them.

It is refused when:

- The variable is not a local of the function.
- A branch ends otherwise (such as `+=` or `a = b = value`), an `if` has no `else`, or no branch assigns the variable.
- A nested function, lambda, class, or comprehension uses the variable, so it could see the value after the return.
- The `if` is inside a `try` or `with`, whose `finally` or `__exit__` runs after the return.
- `return name` shares its line.
- Code may use the variable by its spelling, such as `locals()` or a tracer that reads `frame.f_locals`.
