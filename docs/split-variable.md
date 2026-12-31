# Split Variable

Gives one assignment `name = value` of a function's local, and the reads that only that assignment reaches, a new name (`--new-name`).
The cursor is on the target.
Each part can then be read, renamed, or inlined on its own.

The renamed reads are those after the assignment in its block, including nested statements, up to and including the value of the next `name = value` there.
Reads in the assignment's own value keep the old name.

## What is refused

The tool must prove that only this assignment reaches those reads, and that its value reaches no other:

- The assignment is in a loop body.
- Before the next `name = value`, the variable is deleted or bound another way, also by a `:=` in a generator expression made before then.
- Without a next assignment, a read comes after the block, unless the block ends with `return` or `raise`, or an `if` whose branches all do.
- A later read is possible after an exception that a `try` or `with` around the assignment catches.
- A nested function, lambda, class, or comprehension uses the variable.

Also refused: augmented, annotated, chained, or tuple assignments, `global` and `nonlocal` names, a new name that is invalid or in use, a variable whose only binding this is while it has other uses, a renamed read in an f-string `=` field or template string, the first parameter of a function that uses `super` or `__class__`, and code that may use the variable by its spelling.
