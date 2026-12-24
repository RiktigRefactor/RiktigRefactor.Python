# Simplify Constant Condition

Replaces an `if` statement whose condition literals alone decide with the branch that runs.
The cursor is on the header of the `if` statement or of one `elif` clause, such as on `if` or `elif`.
It is the step after [Unroll Loop](unroll-loop.md), which leaves `if player_number == 1:` for each copy, and after the loop variable is inlined.
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/simplify-constant-condition.md).

## Before

```python
def running_score(self, _result):
    if 1 == 1:
        points = self.player1_points
    else:
        _result += "-"
        points = self.player2_points
    _result += NAMES[points]
    return _result
```

## After

```python
def running_score(self, _result):
    points = self.player1_points
    _result += NAMES[points]
    return _result
```

## What it does

- On `if`, when the condition is true, the body takes the statement's place, dedented; the `elif` and `else` clauses go away.
- On `if`, when it is false: the `else` block takes its place, dedented; or the first `elif` becomes the `if`; or, without either, the statement goes away, and `pass` takes its place if its block would be empty.
- On `elif`, when it is true, its body becomes the `else` block and the clauses after it go away; when it is false, the clause goes away.
- Comments and blank lines in the branch that runs stay; lines inside a multi-line string are not re-indented.

## What is accepted

The condition is made only of:

- literals of numbers (including `True` and `False`, which are ints), strings, bytes, and `None`, with `-` or `+` before a number;
- `not`, `and`, and `or`;
- `==`, `!=`, `<`, `<=`, `>`, and `>=` between two literals of the same kind: numbers, strings, bytes, or `None`, chained or not.

Then the tool evaluates it.
Names (even `__debug__`), calls, displays such as tuples, `is`, `in`, and f-strings are refused: their values can depend on the program or on how Python runs.
Comparing bytes with a string or a number is refused too, because `python -b` makes it warn or raise.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is not on the header of an `if` statement or an `elif` clause (`not-an-if-statement`).
- The condition is anything else (`condition-not-constant`), or evaluating it raises, such as `None < None` (`condition-raises`).
- The code that would be removed changes how the code that is left compiles, although it never runs:
  - it is what makes a name that is left a local (an assignment, import, or `del`), a global (`global`), or a variable of an enclosing function (`nonlocal`, or an assignment that a nested function sees); the tool compares Python's symbol tables before and after (`dropped-code-changes-scopes`).
    At module level, a local and an implicit global are the same, so a module-level assignment that is removed is fine.
  - it has a function's only `yield`, so the function would stop being a generator (`function-kind-would-change`); an `await` alone is fine, as an `async def` is a coroutine either way.
  - it has the only zero-argument `super()` or `__class__` of a class's methods, or the only annotation scope, so the class body would stop creating `__class__` or `__classdict__`, which a metaclass receives as `__classcell__` and `__classdictcell__` (`class-cell-would-change`).
  - it has an annotated assignment in a module or class body, whose presence alone sets up the annotations (`dropped-annotation`).
- A string would become the first statement of a module, class, or function body, and so its docstring (`docstring-would-change`).
- A comment is on a line that would be removed: the header, the `else:` line, or the branch that does not run (`comment-would-be-lost`).
- A block starts on the line of its `if`, `elif`, or `else:`, or is not indented more than the statement (`if-layout-not-supported`).

## Command

```shell
riktig-py simplify-constant-condition --experimental --workspace . --file src/tennis.py --at 25:5 --selection-pattern '(if) 1 == 1'
```
