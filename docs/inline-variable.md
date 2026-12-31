# Inline Variable

Replaces each use of a local variable of a function that is assigned once with its value, and deletes the assignment.
The cursor can be on the assignment or on a use.
The value gets parentheses unless it plainly needs none.

It is refused when:

- The variable is not bound exactly once, by `name = value`.
- The value is not one of these: a constant (or a tuple of constants); a parameter that is never rebound or deleted, with every use in the same scope; any value whose only use is all of `return name`, or of an assignment to plain names, in the very next statement; or any value whose only use is in the very next statement, where [Extract Variable](extract-variable.md) would accept it and give the original program back.
- A use is not in a later statement of the assignment's block, is inside an f-string or template string, is a statement of its own, or is what a `with` statement enters and the value is a tuple.
- The assignment shares its line, or removing it would turn the next string into a docstring.
- Code may use the variable by its spelling.
