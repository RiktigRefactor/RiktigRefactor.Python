# Move to module level

Moves a nested function that captures nothing to module level, before the top-level statement that contains it.
Its calls stay as they are, and now find it as a module global.
It follows Extract Non-capturing Lambda / IIFE: the extracted function can be moved out and then renamed.
The specification has no page for this refactoring yet.

## Before

```python
def score(game):
    if game.tied:
        def tie_score(game):
            return game.points

        result = tie_score(game)
```

## After

```python
def tie_score(game):
    return game.points


def score(game):
    if game.tied:
        result = tie_score(game)
```

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The cursor is not on a function defined once, directly or indirectly inside another function.
- The function uses a variable of an enclosing function (including itself), `super`, or `__class__`.
- Something is evaluated where the function is defined: a decorator, type parameter, annotation, or non-constant default; or a private name that the class mangles.
- The function is used other than by calling it later in the block that defines it.
- The module already uses the name, or it is a builtin, dunder, or submodule name (any entry of the package's directory with the name, or any name where the workspace mentions `__path__`), or a name that unittest or pytest looks up in a module (such as `test_*` or `setup_module`), or a star import involves the module.
- Code may use the name by its spelling.

The function's `__qualname__` loses its `<locals>` parts, and the module gains an attribute.
Moving a function into a class as a method is not supported.

## Command

```shell
riktig-py move-to-module-level --experimental --workspace . --file src/tennis.py --at 12:13
```
