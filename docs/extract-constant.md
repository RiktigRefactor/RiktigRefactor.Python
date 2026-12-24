# Extract Constant

Moves a selected literal to a new module-level constant, with a name the caller gives, and writes the name in its place.
The caller can give more occurrences of the same literal in the same file to replace with the constant; the tool does not look for them itself.
See the specification's [Extract Constant](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/extract-constant.md).

## Before

```python
def running_score(points):
    return {0: "Love", 1: "Fifteen", 2: "Thirty", 3: "Forty"}[points]
```

## After

```python
POINT_NAMES = {0: "Love", 1: "Fifteen", 2: "Thirty", 3: "Forty"}


def running_score(points):
    return POINT_NAMES[points]
```

## What is accepted

- A literal: a number, string, bytes, `True`, `False`, `None`, `...`, a number with `-` or `+`, or a tuple of these.
  CPython makes one object of equal literals in a file, so the constant is the same object the literal was.
- A dict, list, or set display of those, only where no code can get hold of the one shared object: read with `[key]` (a dict or list), with `.get(key)` or `.get(key, default)` (a dict), or as the right operand of `in` or `not in`.
  Each of those gives back an immutable element, a copy (a list slice), or a `bool`.
- The constant is defined after the module's docstring and the imports at its top, so it exists before any other code of the module runs; with no imports, before the first statement.
  A literal has no names and no effects, so evaluating it earlier, and once, cannot change anything.
- A literal next to a keyword or name, as in `return"x"`, gets a space around the name.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The selection is not one of those literals (`not-a-literal`).
- An additional occurrence is not written the same as the selection (`1`, `1.0`, and `True` are equal but not the same), or contains a comment that replacing it would delete.
- A display is used in any other way, such as returned, assigned, iterated, or changed (`mutable-literal-may-escape`).
- An occurrence is somewhere a name would behave differently: a whole expression statement (such as a docstring), an f-string or template string, a match pattern, an annotation, a type alias or type parameter, part of a larger expression that CPython computes once when it compiles (such as `(1, 2)`, `-1`, or `'ab' * 2 + 'c'`), anything evaluated in a class body (including a method's defaults and decorators), or another file.
- The name is not an identifier, is a keyword, is not NFKC-normalized, or starts with two underscores.
- The name is a builtin, a submodule (or any entry of the package's directory with the name, or any name where the workspace mentions `__path__`), or already used in the file or as an attribute of the module anywhere in the workspace, or unittest or pytest looks it up in a module (such as `pytestmark` or `load_tests`).
- Code may list or use the module's names by spelling: `globals()`, `dir()`, `vars()`, `eval`, `exec`, `getattr` and its relatives with the name, `from module import *`, or frames.

## Command

```shell
riktig-py extract-constant --experimental --workspace . --file src/tennis.py --range 12:20-12:67 --selection-pattern '\{0: "Love".*\}' --new-name POINT_NAMES --also 30:12-30:59
```

In a protocol request, the refactoring is `extract-constant`, the location is a range, and the options are `newName` (required) and `additionalOccurrences`.
`--also` gives an additional occurrence in the same file, and may be repeated; `additionalOccurrences` is a list of locations, each with its own optional `selectionPattern`.
`--selection-pattern` checks only the selected literal; each additional occurrence is checked for being the same literal.
