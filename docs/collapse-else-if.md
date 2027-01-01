# Collapse Else-If

Turns an `else:` that holds only an `if` statement into an `elif`.
The cursor is on the `else`, or on the `if` in it.
[Expand Else-If](expand-else-if.md) is the reverse.

## Why it preserves behavior

To Python, an `elif` *is* an `if` in the `else` branch: both have the same syntax tree.
The tool compares the trees of the whole file before and after.

## Layout

The inner `if` with its clauses is dedented to the outer one; lines that begin inside a string keep their text.
A comment after `else:`, and comment lines between it and the `if`, go above the `elif`; comment lines below the inner `if` that are indented as it is stay with it.
Blank lines between `else:` and `if` are removed.
It is refused when the lines cannot be dedented safely: a form feed in the indentation, a backslash joining a header to the line before, or tabs and spaces mixed in different ways.
