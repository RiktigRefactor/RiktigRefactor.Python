# Introduce Parameter

Turns an expression in a function into a parameter, and passes the expression at every call, in the whole workspace.
It makes a hidden choice visible to the callers, such as a rate, or a clock that a test wants to replace.
It is the inverse of [Replace Parameter with Value](replace-parameter-with-value.md).
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/introduce-parameter.md).

## Before

```python
def total(price, count):
    return price * count * 1.25


def bill(price):
    return total(price, 2) + total(price, count=3)
```

## After

With `1.25` selected and the name `tax`:

```python
def total(price, count, tax):
    return price * count * tax


def bill(price):
    return total(price, 2, 1.25) + total(price, count=3, tax=1.25)
```

- The parameter and its argument come last.
  The argument is passed by name in a call that has named arguments.
- When the function has parameters with default values, or keyword-only ones, the new one is keyword-only: `def total(price, count=1, *, tax)`.
- One place is replaced; other places with the same expression stay.
- When the selection is the whole value of `tax = 1.25`, the first statement of the function, and the new name is `tax`, the assignment goes away.
  Replace Parameter with Value leaves the code like that.
- The parameter gets no annotation.

## With a default value

`--use-default-value` (`useDefaultValue`) leaves every call as it is:

```python
def total(price, count, tax=1.25):
    return price * count * tax
```

This works for a method, for a function that is used as a value, and for one with callers outside the workspace.
The selection must be an immutable literal: a number, a string, `True`, `False`, `None`, or a tuple of these.

## Which expressions

These can be anywhere in the function, also in a loop, a branch, or a nested function:

- an immutable literal;
- the name of a global that is bound once for good, such as a constant, a function or an import, or of a builtin.

Any other expression must be evaluated once in each call, before anything that can be seen:

- in a statement directly in the body, after nothing but the docstring, `pass`, and assignments of literals and stable names to local variables;
- in that statement, after nothing but literals and stable names, and not in a part that may be skipped;
- not in a generator or an `async` function, whose body runs later than the call.

Such an expression is made of names, literals, attributes, subscripts, calls, operators, and displays such as `[a, b]`.

It can read the parameters of the function.
The call's argument then takes the place of the parameter: with `price * count` selected, `total(cost, 2)` becomes `total(cost, 2, cost * 2)`.
So the argument is evaluated twice, and must be an immutable literal or a variable that certainly keeps its value.

## Why it preserves behavior

The caller evaluates the expression after all other arguments, right before the body starts.
What the body did before the selection cannot be seen, so the expression gives the same value, has the same effects at the same time, and raises the same exception.
A literal or a constant gives the same value at any time.
The tool finds every call, and checks in the new program that each name in the new argument means what it meant in the function.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The new name is not a valid name (`invalid-identifier`), or the function uses it (`name-already-used`).
- The selection is not in the body of a `def` (`statement-not-supported`), or is in an f-string, a pattern, or an annotation, or has a comprehension, `lambda`, `await`, `:=`, a private name, or something that sees the running function, or reports it, such as `locals()`, `warnings.warn(...)`, or a call of `logging` (`expression-not-extractable`).
- It is not evaluated exactly once (`evaluated-conditionally`), or something runs before it (`evaluation-order-changes`), or it is a condition whose truth would be tested twice, as for [Extract Variable](extract-variable.md) (`truth-test-count-changes`).
- It reads a local variable, or a parameter that was assigned before (`expression-uses-local`).
- A name in it means something else at a call, or nothing: a local variable hides it, or the file does not import it (`name-differs-at-call`).
  No import is added.
- An argument that would be evaluated twice may give another value or do something (`argument-not-repeatable`).
- The function has `*args`, `**kwargs`, or a decorator (`function-not-supported`); with `--use-default-value`, `@staticmethod` and `@classmethod` are fine.
- Not every call can be found, or text such as a doctest may call the function (`calls-not-traced`, `dynamic-access-possible`), or a call unpacks arguments or does not bind (`call-not-analyzable`).
- With `--use-default-value`: the selection is not an immutable literal (`default-value-not-immutable`), or a call passes an argument that the new parameter would take (`call-not-analyzable`).
- Something may call the function because of its name (`runtime-protocol-name`), such as pytest, which would look for a fixture with the name of the parameter; with `--use-default-value` it still can.

The tool assumes that no code depends on a call failing because it passes too many arguments.
With `--use-default-value`, a direct call that does so is refused, but not one that the tool does not follow, such as `Shop(4, 9)` for a parameter of `__init__`, or `total(*prices)`.

When code outside the workspace may call the function, the result has the warning `visible-outside-workspace`, except with a default value.

## Command

```shell
riktig-py introduce-parameter --experimental --workspace . --file src/prices.py --selection-pattern 'count \* (1\.25)' --new-name tax
```
