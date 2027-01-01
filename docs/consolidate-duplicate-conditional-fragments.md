# Consolidate Duplicate Conditional Fragments

When every branch of an `if`/`elif`/`else` chain ends with the same statement, moves one copy of it after the `if`.
The cursor is on the `if` (not an `elif`).
[Move Statement into Branches](move-statement-into-branches.md) is the opposite.

## Why it preserves behavior

Because there is an `else`, exactly one branch runs.
Running its last statement and then leaving is the same as leaving and then running it, and a branch that leaves earlier skips it either way.
The copies have the same syntax tree, with names bound to the same symbols.
A shared last `return`, `raise`, `break`, or `continue` moves too.
A branch left empty gets `pass`.

## What is refused

- The chain has no `else`; `match` statements are not supported.
- The branches do not end with the same statement; only trailing duplicates are moved.
- The statement has a `global` or `nonlocal` declaration, or is an annotated assignment outside a function.
- The layout: a copy shares a line, a branch is not indented more than the `if`, tabs and spaces are mixed, a form feed is in the indentation, or a backslash precedes the `if`, a branch's first statement, or a copy.

The copy of the last branch is kept, with its comments and spacing.
