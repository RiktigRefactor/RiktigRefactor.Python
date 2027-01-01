# Introduce Empty Conditional

Puts an `if` with an `else`, both with only `pass`, before the statement at the cursor.
It is the first step of [lifting a condition](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/recipes.md#the-same-condition-is-tested-again-and-again-in-nested-code): [Move Statement into Branches](move-statement-into-branches.md) then fills the branches.
[Remove Empty Conditional](remove-empty-conditional.md) is the inverse.
Both branches do nothing, so only evaluating the condition could matter: the accepted ones run no code of the program, cannot raise, and assign nothing.

## What is accepted

- A statement of a function that starts its line.
- A condition on one line made of these tests, with `not`, `and`, and `or`:
  - `name is None` and `name is not None`, also with `True`, `False`, and `...`;
  - `name == literal` and `name != literal`, in either order, with an int, bool, str, or `None` literal;
  - `name` alone.
- Each `name` is a local or parameter of that function, certainly assigned before the statement, that no nested function binds and no code uses by its spelling.

`==` and `name` alone call methods of the value.
They are proven harmless when every binding of the variable is `name = value` with a literal or a `not`, `is`, or `in` expression.
Otherwise `name == literal` needs `--allow-custom-equality`, which assumes the equality of the builtin types (warning `custom-equality-assumed`), and `name` alone needs the next option.

### Plain booleans

`--allow-unproven-boolean` assumes that a variable, or `name.attribute` without two leading underscores, that is a test by itself holds `True` or `False`, that the attribute exists, and that reading it runs no code.
The result has the warning `boolean-assumed` for each.
The option says nothing about comparisons.

Also refused: a cursor on an `elif`, on a statement after `:` or `;`, on a docstring, or outside a function.
