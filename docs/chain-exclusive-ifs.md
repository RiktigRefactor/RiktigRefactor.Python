# Chain Exclusive Ifs

Joins an `if` with the `if` right after it into one `if`/`elif` chain, when at most one of their conditions can be true.
The cursor is on the first one's header; apply it again there to chain a longer run.
Only the second `if` changes, to `elif`.

## Why it preserves behavior

The forms differ only after a branch of the first statement ran: the original then evaluates the second's conditions.
All conditions compare one local with literals that are unequal between the two statements, and the branch cannot change the variable, so they are all false, and evaluating them does nothing.

## Custom equality

`name == literal` calls `__eq__`, which may have effects, raise, or be true for two literals.
The builtin equality is proven when every binding of the variable is `name = literal` with an int, bool, str, or `None`.
Otherwise, as for a parameter, `--allow-custom-equality` assumes it, with the warning `custom-equality-assumed`; the chain behaves differently if the assumption is wrong.

## What is refused

- Not two adjacent `if` statements of one block of a function, without `else`.
- A condition other than `name == literal` (either order; int, str, `True`, `False`, or `None`) on the same local or parameter.
  [Extract Variable](extract-variable.md) can name an attribute first.
- Literals that are equal across the statements, such as `1` and `True`.
- The variable may change after a branch of the first statement was chosen: that body binds it, a nested function declares it, a generator expression assigns it, or the function deletes it anywhere.
- Code may read or assign it by its spelling, including `f_locals`.
