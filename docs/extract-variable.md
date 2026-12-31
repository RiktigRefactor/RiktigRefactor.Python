# Extract Variable

Assigns a selected expression to a new local (`--new-name`) just before its statement, and puts the name in its place.

## Where it applies

The statement is in a function and starts its line: an expression, assignment, augmented assignment, `return`, `raise`, `if` condition (not `elif`), or `for` iterable.
The expression must be evaluated exactly once: not after `and` or `or`, in a conditional branch, a later comparison, a lambda, or a comprehension.

## Evaluation order

The expression is now evaluated first, which is accepted only when nothing is evaluated before it in the statement, or everything before it is stable, or it is stable itself.
Stable means no effect, cannot raise, and the same value whatever runs around it: literals, lambdas without defaults, parameters and certainly assigned locals that nothing else changes, module globals bound once before, and builtins that nothing replaces.
So in `log("a") + log("b")`, `log("b")` cannot be extracted, and in `obj.method(f())` neither can `f()`.

To name a call that may not be moved, such as `request.args.get("age")`, first [Extract Method](extract-method.md) it into `read_age()`, then extract the name `read_age`, without parentheses.

## All occurrences

`--all` replaces every occurrence of the expression in the function (the same syntax tree with names that mean the same), or refuses.
It refuses an occurrence that the variable cannot replace (another branch, nested scope, f-string, pattern, annotation, augmented target), and anything between the occurrences that may change the value.

### What is known to change nothing

Everything counts as a change except:

- assignments to locals;
- operations and simple builtins such as `len` and `str` on plain values;
- reading an attribute or element where no workspace class has code for that;
- `if`, `while`, `for` over `range`, and `raise` of literals;
- `append`, item assignment, `len`, and loops on a list or dict that has not left the function;
- `print` and `logging` of plain values, unless their output can be replaced.

When the expression has a call, comprehension, or property, the last two count as changes too.
The way out is a function that each occurrence calls: [Extract Non-capturing Lambda / IIFE with `--all`](extract-iife.md#all-occurrences), which the refusal suggests.

### Attribute reads that you vouch for

`--allow-attribute-reads` asserts that a chain of attribute reads, such as `item.name`, has no effect and keeps its value, with the warning `attribute-reads-assumed`.
The tool still refuses visible changes: assigning or deleting that attribute, reassigning the variable, or a kept `vars(item)` dictionary.
You answer for the rest: calls or properties that change it, other aliases of the object, assignments to the class, and `yield` or `await` in between.

## Additional occurrences

`--also RANGE` replaces further occurrences in the same or a later statement of the block.
The selection must be a literal, a stable name that is not assigned in between, or a lambda that each occurrence calls at once.
`--allow-fewer-evaluations` accepts other expressions, with the warning `fewer-evaluations`, and gives up behavior preservation.
A variable that the expression reads and that is assigned in between is still refused.

## Naming a condition

A condition such as `isinstance(age, int) and age >= 18` can be named when every operand that is tested again certainly gives a bool or plain value: `is`, `in`, `not`, `isinstance`, `callable`, `hasattr`, `bool`, `any`, `all`, plain locals, and comparisons of these.
The last operand can be anything.
`--allow-repeated-truth-tests` names others too, such as `first < 4` for a parameter, with the warning `truth-tested-again`.

## Also refused

An invalid or used name; a selection that is not one expression, or is starred, a slice, a target, in an f-string, or contains `:=`, a lambda, or a comprehension (a whole lambda without defaults is fine); and functions that use `locals`, `vars`, `dir`, `eval`, `exec`, or frames.

The edit is checked: it compiles, other names bind as before, and the new name is one new local.
