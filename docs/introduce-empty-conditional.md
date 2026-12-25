# Introduce Empty Conditional

Puts an `if` with an `else`, both with only `pass`, before the statement at the cursor.
It is the first step of [lifting a condition](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/recipes.md#the-same-condition-is-tested-again-and-again-in-nested-code): [Move Statement into Branches](move-statement-into-branches.md) then fills both branches with the statements after it.
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/introduce-empty-conditional.md).

## Before

```python
def cost(age, kind):
    price = 35
    if age < 6:
        price = 0
    return price
```

## After

With the condition `kind is None` and the cursor on the inner `if`:

```python
def cost(age, kind):
    price = 35
    if kind is None:
        pass
    else:
        pass
    if age < 6:
        price = 0
    return price
```

## Why it preserves behavior

Both branches do nothing, so only evaluating the condition could matter.
The accepted conditions run no code of the program, cannot raise, and assign nothing.

## What is accepted

- A statement of a function that starts its line.
- A condition made of these tests, with `not`, `and`, and `or`:
  - `name is None` and `name is not None`, also with `True`, `False`, and `...`;
  - `name == literal` and `name != literal`, in either order, with an int, bool, str, or `None` literal;
  - `name` alone.
- Each `name` is a local variable or parameter of that function, certainly assigned before the statement.

`name == literal` calls the `__eq__` of the value, and `name` alone its `__bool__` or `__len__`.
They are proven harmless when every binding of the variable is `name = value`, where the value is a literal or a `not`, `is`, or `in` expression.
Otherwise, `name` alone is refused (`truth-not-proven`) unless it is [assumed to be a boolean](#plain-booleans), and `name == literal` needs `allowCustomEquality` (`--allow-custom-equality`), which assumes the equality of the builtin types, with the warning `custom-equality-assumed`.

### Plain booleans

`if verbose:` for a parameter could call the `__len__` of a list, and `if self.verbose:` could run a property.
`allowUnprovenBoolean` (`--allow-unproven-boolean`) assumes that a variable or an attribute that is a test by itself holds `True` or `False`, that the attribute exists, and that reading it runs no code.
The attribute is `name.attribute`, where `name` is a local as above, and does not start with two underscores.
The result has the warning `boolean-assumed` for each, unless the truth is proven anyway.
The option says nothing about `verbose == True`, which is a comparison.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The condition is not one expression on one line (`invalid-condition`), or has anything but the tests above, such as an attribute or a call (`condition-not-supported`).
  Make a local of it first, with [Extract Variable](extract-variable.md).
- A variable is not a local of the function (`variable-not-local`), may be unassigned (`variable-may-be-unbound`), or is bound by a nested function (`variable-may-change`), or code may use it by its spelling (`dynamic-access-possible`).
- The cursor is on an `elif` clause, on a statement after a colon or `;`, or on code outside a function (`statement-not-supported`), or on the docstring (`docstring-would-change`).

## Inverse

[Remove Empty Conditional](remove-empty-conditional.md) deletes the `if` again.

## Command

```shell
riktig-py introduce-empty-conditional --experimental --workspace . --file src/prices.py --selection-pattern '(if) age < 6' --condition 'kind is None'
```
