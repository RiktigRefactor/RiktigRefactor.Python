# Replace Parameter with Value

When every call of a function passes the same literal for a parameter, assigns that literal to the parameter's name first in the body, and removes the parameter and the argument of every call.
The cursor is on the parameter, in the `def` or in the body.
The specification's page is [refactorings/replace-parameter-with-value.md](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/replace-parameter-with-value.md).

## Before

```python
def running_score(game, _result):
    for player_number in range(1, 3):
        if player_number == 2:
            _result += "-"
        _result += str(game[player_number - 1])
    return _result


def score(game):
    return running_score(game, "")
```

## After

```python
def running_score(game):
    _result = ""
    for player_number in range(1, 3):
        if player_number == 2:
            _result += "-"
        _result += str(game[player_number - 1])
    return _result


def score(game):
    return running_score(game)
```

The body may assign the parameter, so the value is always assigned, never substituted.
When the body only reads it, [Inline Variable](inline-variable.md) can then replace the reads with the literal.

The assignment goes after the docstring, above any comment lines over the first statement.
A literal with a line break outside brackets and strings is put in parentheses.

## What is accepted

- A parameter of a function defined with `def` (also `async def`, generators, and nested functions) that has no default, in a function without `*args` or `**kwargs`.
- Every call of the function can be found: the same tracing that Rename uses for parameters, so the function is not a method, a lambda, or decorated, is bound once, is used only by calling it (by name, through `from m import f`, or as `m.f`) or in `inspect.signature(f)` and `f.__name__`, which [cannot call it](limitations.md#replace-parameter-with-value), and is not reachable by its spelling.
- Every call passes the parameter, by position or by keyword, the same literal: a string, bytes, number (including `-1`), `True`, `False`, `None`, or `...`, with the same type and value (`1`, `1.0`, and `True` differ).
  A literal is immutable and evaluating it does nothing, so evaluating it once per call in the body, instead of at the call, changes nothing else in the order or number of evaluations.
- Every call binds its arguments to the parameters exactly: no `*` or `**` unpacking, not too many positional arguments, no unknown or position-only keyword, and no missing argument.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is not on a parameter of a `def` (`not-a-parameter`).
- The parameter cannot be removed cleanly (`parameter-not-removable`): see above, and also a removal that would leave a lone `*` or `/` (`def f(a, *, p)`), a backslash next to the parameter, or a body on the `def` line.
- A call cannot be found (`calls-not-traced`), or cannot be matched to the parameters, or has the argument in parentheses or next to a backslash (`call-not-analyzable`).
- A call passes something else, or nothing, or the function is never called (`argument-values-differ`).
  An argument that is a variable is refused even when it always holds the literal.
- Code may use the parameter by its spelling, such as `locals()` in the body or frame access anywhere (`dynamic-access-possible`).

After the edits, the tool re-parses, compiles, runs the re-binding check, and checks that each edited module's syntax tree is the old one with exactly the parameter, the arguments, and the new assignment changed.

## Command

```shell
riktig-py replace-parameter-with-value --experimental --workspace . --file src/tennis.py --at 23:25 --selection-pattern _result
```
