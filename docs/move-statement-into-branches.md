# Move Statement into Branches

Moves the statement right after an `if`/`elif`/`else` chain to the end of each branch.
The cursor is on that statement.
[Consolidate Duplicate Conditional Fragments](consolidate-duplicate-conditional-fragments.md) is the opposite.

## Why it preserves behavior

With an `else`, exactly one branch runs, and the statement runs exactly when that branch completes normally.
A branch that ends with `return`, `raise`, `break`, or `continue` gets no copy.
The copies stay in the same block, so the same statements surround them and their names bind as before.

## What is refused

- The chain has no `else`, or no branch reaches the statement.
- The statement has a `global` or `nonlocal` declaration, or is an annotated assignment outside a function.
- A later branch declares `global` or `nonlocal` a name that the statement uses.
- The layout: the statement or a branch's last statement shares a line, a branch is on its header's line or not indented more than the `if`, tabs and spaces are mixed, a form feed is in the indentation, or a backslash precedes the `if`, the statement, or a branch's first or last statement.

A copy goes right after the branch's last statement, and replaces a lone `pass` without a comment.
