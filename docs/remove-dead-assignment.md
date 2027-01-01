# Remove Dead Assignment

Deletes an assignment `name = value` to a local variable of a function that is never read, when evaluating the value does nothing.

It is refused unless all of this holds:

- The cursor is on the single target of the assignment, which has its line to itself, and removing it would not turn the next string into a docstring.
- The variable is never read, deleted, augmented, or declared `nonlocal`, and no code may use it by its spelling.
- The value is a constant, a parameter that is never deleted, or a list, tuple, set, or dictionary of such values (set elements and dictionary keys are constants).

An object that the variable held before can now be released later.
