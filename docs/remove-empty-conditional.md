# Remove Empty Conditional

Deletes an `if` whose branches hold only `pass`, or the clauses at its end that do.
The clause at the cursor and all clauses after it go away: on `if`, the whole statement; on an `elif`, the rest of the chain; on `else`, only `else: pass`.
It is the inverse of [Introduce Empty Conditional](introduce-empty-conditional.md).
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/remove-empty-conditional.md).

## Before

```python
def cost(age, kind):
    price = 35
    if kind is None:
        pass
    elif kind is True:
        pass
    if age < 6:
        price = 0
    return price
```

## After

With the cursor on `if kind`:

```python
def cost(age, kind):
    price = 35
    if age < 6:
        price = 0
    return price
```

`pass` takes the place of an `if` that is the only statement of its block.
A comment in what goes away is dropped, with the warning `comment-lost`.

## Why it preserves behavior

Whichever branch ran did nothing, so only evaluating the conditions could matter.
They are [the conditions that Introduce Empty Conditional accepts](introduce-empty-conditional.md#what-is-accepted), which run no code of the program, cannot raise, and assign nothing.
An `else` has no condition, so removing it alone needs no proof.

## Options

| Option | A condition that may also go away | Warning |
| --- | --- | --- |
| `--allow-custom-equality` (`allowCustomEquality`) | `name == literal` for any local, whose equality is assumed to be that of the builtin types | `custom-equality-assumed` |
| `--allow-unproven-boolean` (`allowUnprovenBoolean`) | `name` and `name.attribute` alone, which are [assumed to be plain booleans](introduce-empty-conditional.md#plain-booleans) | `boolean-assumed` |
| `--allow-fewer-evaluations` (`allowFewerEvaluations`) | Any, such as `item.quality > 0`; what evaluating it did, such as raise for a missing attribute, no longer happens | `fewer-evaluations` |

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- A branch from the cursor on holds something other than `pass`, also `...` or a string (`branch-not-empty`).
- Evaluating a condition may do something, for the same reasons and with the same codes as in [Introduce Empty Conditional](introduce-empty-conditional.md#what-is-refused).
- Also with `--allow-fewer-evaluations`: a condition that has the only binding of a local (`:=`), the only `yield`, or the only `super()` (`dropped-code-changes-scopes`, `function-kind-would-change`, `class-cell-would-change`).
- A string would become a docstring (`docstring-would-change`).

## Command

```shell
riktig-py remove-empty-conditional --experimental --workspace . --file src/prices.py --selection-pattern '(if) kind is None'
```
