# Replace Condition with Known Value

Writes `True` or `False` in place of a condition that an `if` around it already decided.
The selection is the whole condition, or one operand of its `and`, `or`, or `not`.
[Simplify Constant Condition](simplify-constant-condition.md) can then remove the code that never runs.
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/replace-condition-with-known-value.md).

## Before

```python
def cost(age, kind):
    if kind is None:
        price = 35
        if age < 6 and kind is None:
            price = 0
    else:
        price = 19
        if kind is None:
            price = 25
    return price
```

## After

With each repeat of `kind is None` selected in turn:

```python
def cost(age, kind):
    if kind is None:
        price = 35
        if age < 6 and True:
            price = 0
    else:
        price = 19
        if False:
            price = 25
    return price
```

## What is known

- In the body of an `if` or `elif`, its condition is true; in the clauses after it, false.
- When `a and b` is true, so are both; when `a or b` is false, so are both; `not` turns it around.
- `!=` is the opposite of `==`, and `is not` of `is`.
- When `name == "a"` is true, `name == "b"` is false; that `name == "a"` is false says nothing about `"b"`.
  The same holds for `is`.

An `and` with an operand that is known to be false is false, whatever the operands after it are, since they never run.
So `name != "a" and name != "b"` is false where `name == "a"`, and the whole can be selected.

## Why it preserves behavior

The variable is a local that nothing binds between the outer test and the repeat, so the repeat tests the same object.
The tests, which are [those of Introduce Empty Conditional](introduce-empty-conditional.md#what-is-accepted), run no code of the program and give the same answer for the same object.
So the repeat gives what the outer test implies, and not evaluating it cannot be seen.

`allowCustomEquality` (`--allow-custom-equality`) assumes the equality of the builtin types where it is not proven, with the warning `custom-equality-assumed`.

`allowUnprovenBoolean` (`--allow-unproven-boolean`) does the same for the truth of [a flag](introduce-empty-conditional.md#plain-booleans), `verbose` or `self.verbose`, with the warning `boolean-assumed`.
An attribute can change through another name, so for `self.verbose` nothing in between may assign an attribute `verbose` of any object.
Where the code in between may run other code, such as a call, no code of the workspace may assign one either, except `self.verbose = ...` in an `__init__`, or declare `global verbose`, since the object may be a module.
The tool does not find assignments by spelling, such as `setattr(self, name, value)`.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- No `if` around the selection decides it (`condition-not-known`).
- The variable may be bound or deleted in between (`variable-may-change`).
  Everything in a loop around the selection counts, when the loop is inside the branch, and so does everything in the statement that holds the selection.
- The condition has another test, such as a comparison of an attribute, which any call could change (`condition-not-supported`), or the variable is not a local of the function that directly holds the selection (`variable-not-local`).
- The equality or truth is not proven (`equality-not-proven`, `truth-not-proven`).
- The value of `name` is used, not only its truth, as in `return name` (`condition-value-is-used`).
- An operand that never runs would go away, and it assigns, yields, or has a scope of its own (`dropped-operand-not-supported`).

## Command

```shell
riktig-py replace-condition-with-known-value --experimental --workspace . --file src/prices.py --selection-pattern 'age < 6 and (kind is None)'
```
