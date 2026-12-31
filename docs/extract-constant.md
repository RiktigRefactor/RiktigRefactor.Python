# Extract Constant

Moves a selected literal to a new module-level constant, after the docstring and leading imports, and writes the name in its place.

## What is accepted

- A literal: a number, also signed, string, bytes, `True`, `False`, `None`, `...`, or a tuple of these.
- A dict, list, or set display of those, only where no code can get hold of the one shared object: read with `[key]` or `.get(...)`, or as the right operand of `in` or `not in`.

A literal has no names or effects, so evaluating it earlier, and once, changes nothing.

## Other occurrences

`--also RANGE` (`additionalOccurrences`, [several locations](command-line.md#several-locations)) replaces further ones, which must be written the same.
`--all` (`allOccurrences`) replaces every occurrence in the file of the same type and value, however spelled, or refuses; use it when they all mean the same fact.
A refusal lists each obstacle, and suggests the `--also` options that succeed.
`--selection-pattern` checks only the selection.

## What is refused

- An occurrence where a name would behave differently: a whole statement (such as a docstring), an f-string or template string, a match pattern, an annotation, a type alias or parameter, anything evaluated in a class body, or another file.
- A name that is invalid, starts with two underscores, is a builtin or submodule, is in use in the file or as an attribute of the module, or that unittest looks up.
- The workspace has the name anywhere, also in a string or comment, and code may use the module's names by spelling; or the module gets globals with computed names.
