# Chain Exclusive Ifs

Joins an `if` statement with the `if` statement right after it into one `if` / `elif` chain, when at most one of their conditions can be true.
The cursor is on the header of the first statement, such as on `if`.
The first statement may already have `elif` clauses, so a run of statements is chained by applying it again with the cursor in the same place.
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/chain-exclusive-ifs.md).

## Before

```python
def describe(speed):
    state = "idle"
    if speed > 0:
        state = "running"
    trace = []
    if state == "idle":
        trace.append("idle")
    if state == "running":
        trace.append("running")
    return trace
```

## After

```python
def describe(speed):
    state = "idle"
    if speed > 0:
        state = "running"
    trace = []
    if state == "idle":
        trace.append("idle")
    elif state == "running":
        trace.append("running")
    return trace
```

Only the `if` of the second statement changes, to `elif`; comments and blank lines between the statements stay.

## Why it preserves behavior

The two forms differ only after a branch of the first statement ran: the original then evaluates the second statement's conditions, and the chain does not.
Every condition is `name == literal` on one local variable, the literals of the two statements are pairwise unequal, and the branch that ran cannot change the variable.
So the variable still equals that branch's literal, and every condition of the second statement is false; evaluating it has no effect when `==` is the builtin equality of int, bool, str, or `None`, which is an equivalence relation.

## Custom equality

`name == literal` calls the value's `__eq__`, which a class can define to have effects, raise, or be true for two of the literals.
The tool proves the builtin equality when every binding of the variable in the workspace is `name = literal` with an int, bool, str, or `None` literal, in its own function.
A parameter, or a variable assigned anything else, such as `points = self.player1_points`, is refused (`equality-not-proven`).

With `allowCustomEquality` (`--allow-custom-equality`), which the refusal suggests, the tool assumes the builtin equality instead, and the result has a `custom-equality-assumed` warning at the variable in the first condition.
The option lifts no other refusal, and there is no warning when the equality is proven anyway.
The chain then behaves differently if the variable holds an object whose `__eq__` has effects, raises, or is true for two of the literals.

## What is accepted

- Both statements are `if` statements of the same block of a function, the second right after the first, and neither has an `else`.
- Every condition is `name == literal` or `literal == name`, with an int literal (a sign is allowed), `True`, `False`, a str literal, or `None`.
- `name` is the same local variable or parameter in every condition, of the function that contains the statements.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is not on the header of an `if` statement, or is on an `elif` clause (`not-an-if-statement`).
- The next statement of the block is not an `if` statement (`next-statement-not-if`).
- Either statement has an `else` clause (`if-has-else`): an `else` of the second statement runs after a branch of the first in the original, and would not in the chain.
- A condition has another form, compares an attribute (`self.points == 0`), another operator, a float, bytes, or another kind of literal, or the conditions compare different variables (`condition-not-supported`).
  Every condition must compare the same local; [Extract Variable](extract-variable.md) of the attribute before the first statement, with the other conditions as additional occurrences, makes one; the chain then needs `allowCustomEquality`.
- The variable is a global, a class attribute, or a variable of an enclosing function, or the statements are at module level or in a class body (`variable-not-local`): a call in a body could change it.
- A literal of the first statement equals one of the second statement, such as `1` and `True`, `0` and `False`, or the same literal twice (`conditions-not-exclusive`).
- The variable may change after a branch of the first statement was chosen (`variable-may-change`).
  Only reads, and bindings in the function itself outside the first statement, are allowed, so these are refused:
  - a body of the first statement binds or deletes it, in any way, such as `for`, `with ... as`, `except ... as`, `import`, `:=`, or a `match` capture;
  - a nested function or class binds or declares it, such as with `nonlocal`;
  - a generator expression assigns it with `:=`, which happens whenever the generator goes on;
  - the function deletes it, anywhere.
- Code may read or assign the variable by its spelling: `locals()`, `vars()`, `eval`, `exec`, frames, or `f_locals`, which assigns the local since Python 3.13 (`dynamic-access-possible`).
- The variable's builtin equality is not proven, as above (`equality-not-proven`).

## Command

```shell
riktig-py chain-exclusive-ifs --workspace . --file src/describe.py --at 6:5 --selection-pattern '(if) state == "idle"'
```
