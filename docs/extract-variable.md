# Extract Variable

Assigns a selected expression to a new local variable, in a statement inserted just before the expression's statement, and puts the variable in place of the expression.
The caller gives the name (`newName`).
The caller can also ask for all occurrences in the function (`--all`), or give some (`--also`).
The specification's page is `refactorings/extract-variable.md`.

## Before

```python
def total_cost(price, qty, shipping):
    return price * qty + shipping
```

## After

```python
def total_cost(price, qty, shipping):
    subtotal = price * qty
    return subtotal + shipping
```

## Where it applies

The expression must be in a statement of a function (not at module level or directly in a class body), and that statement must start its line.
It can be in the value of an expression statement, an assignment, an augmented assignment, `return`, or `raise`, the condition of an `if` (not an `elif`), or the iterable of a `for`.

The expression is evaluated once each time the statement runs, both before and after, so it must not be where it might be evaluated zero times or many: after the first operand of `and` or `or`, in a branch of a conditional expression, after the second operand of a comparison chain, or in a lambda or comprehension.

## Evaluation order

The new statement evaluates the expression before anything else in its statement.
That is accepted only when nothing that the statement evaluates before the expression could tell the difference, which the tool proves in one of three ways:

- nothing is evaluated before it, as for the leftmost operand or the whole value;
- everything evaluated before it is stable;
- the expression itself is stable.

Stable means that evaluating it has no effect, cannot raise, and gives the same value whatever runs around it:

- a literal, a negative number, or a tuple or list of stable items;
- a lambda without default arguments: creating it runs no code, and it reads the variables it captures only when it is called;
- a parameter, or a local assigned by an earlier `name = value` statement of a block that contains the statement, or by the header of a `for` or `with` whose body contains it, that is never deleted, bound by `except ... as`, or assigned by a nested function, nor by a `:=` in a generator expression that may exist by then, as in `later = (n := x for x in items)`, where `next(later)` assigns `n`;
- a module global of the same file bound once, by a top-level `def`, `class`, import, or `name = value` before the function's top-level statement, that no `global` statement names and that nothing rebinds from outside (an attribute write, `setattr`, `globals()`, and the like);
- a builtin that the module does not bind and that nothing in the workspace may replace: not by an attribute assignment, `setattr`, or `delattr`, nor through `builtins.__dict__`, a string that names it, such as the one `mock.patch` takes, or a name that code computes.

For example, in `log("a") + log("b")`, extracting `log("b")` would call it first, so it is refused; in `describe(compute(x))`, `compute(x)` can be extracted when `describe` is a module function defined before.
A method call such as `obj.method(f())` looks up `obj.method` before `f()` runs, so extracting `f()` is refused; extract the whole call instead.

## Injecting a call without moving it

A call such as Flask's `request.args.get('age', type=int)` may not be moved earlier, so its value cannot always become a variable.
A function that makes the call can, because the call itself stays where it was:

1. [Extract Method](extract-method.md) on the call gives `read_age()`.
1. Extract Variable on the name `read_age`, without its parentheses, gives `get_age = read_age` before the statement, and `get_age()` in it.
1. Extract Method on the statements after it makes `get_age` a parameter, so a test can pass `lambda: 70`.

[Extract Non-capturing Lambda / IIFE](extract-iife.md) on the call, then Extract Variable on the lambda, gives `get_age = lambda: request.args.get('age', type=int)` instead of the first two steps.

The function or lambda must itself be where it is always evaluated, so not after `and`.

## All occurrences

`--all` (protocol option `allOccurrences`) replaces every occurrence of the expression in the function, or refuses.
Use it to change the expression in one place afterwards: no occurrence stays behind unnoticed.
The selection can be any of them.

```python
# Before
def report(size, log):
    log(size)
    if size > 1:
        log("large", size)

# After, with --all
def report(size, log):
    length = size
    log(length)
    if length > 1:
        log("large", length)
```

- An occurrence is the same expression in the syntax tree, whatever its formatting, comments and parentheses, with names that can mean the same.
  `rate` is another variable in `[rate for rate in rates]`, and `"rate"` is text, so neither is one.
  `a + b` is one in `a + b + c`, but not in `c + a + b`, which adds `c + a` first.
- The variable is assigned before the statement of the first occurrence, and every other occurrence follows the rules of [additional occurrences](#additional-occurrences).
- An occurrence that the variable cannot replace refuses the whole: in another branch, a nested function, lambda, comprehension, or class, an f-string, a match pattern (also `case None:`), an annotation, a type alias, or the target of an augmented assignment such as `size += 1`, which reads it.
- What may change the value in the middle refuses it too, also with `--allow-fewer-evaluations`: an assignment of a variable that the expression reads, and any code that is not known to leave what the expression reads alone ([below](#what-is-known-to-change-nothing)).
  In the middle is from the statement of the first occurrence to the last occurrence, or to the end of a loop around it, and in a nested function that exists by then.
  A call around the last occurrence, or the assignment of its value, comes after it: `log(order.total)` is no obstacle when nothing follows.
- The refusal has a reason with a location for each of these, and suggests only what was tried and succeeds: the `--also` options for the occurrences that are safe, and the command of the next section.
- The result has `replacedOccurrences`, and the command prints it; one is a success too.

### What is known to change nothing

- Calls of builtins that only read, such as `len`, `sorted`, `print` and `isinstance`; of modules such as `math`, `re`, `itertools` and `datetime`; of `logging` functions, and of a logger that is assigned `logging.getLogger(...)`.
- Calls of the methods that only read the builtin types, such as `prices.count(5)` and `names.get("a")`, unless a class of the workspace has a method of that name.
- Calls of a function of the workspace, of a method through `self`, and of a class, when the same holds for all of its body.
- An assignment to another attribute: `order.name = ""` for `order.total * 2`, but not when `total` is a property.
  Every object counts as possibly the same one: `other.total = 5` is a change of `order.total`.
- A change of an object that the function made itself, such as `found.append(1)` after `found = []`, and that it has not put into another object or passed on.
- Anything, when the expression reads only numbers and strings: a parameter such as `size: int`, or a variable or a global that is only assigned such values.

Everything else counts as a change: a call of a parameter or of another library, a `with` of anything but `open`, `await`, `yield`, an `import`, a decorator.
So does `groups[key]` where a file of the workspace mentions `defaultdict` or `__missing__`, since reading may add an element.

An operator, an iteration, and the reading of an attribute count as harmless, unless the attribute is a property of the workspace that does something.
So an iterator that the expression or a loop in the middle uses up is not seen: `list(lines)` for an open file gives nothing the second time.
Neither is `size += 1` for a number that is an array of a library, which changes the array itself.

### When the value changes in the middle

```python
def report(a, b, log):
    log(a + b)
    a = a * 2
    log(a + b)
    return a + b
```

One variable cannot be both sums, but one function can, because each call evaluates the expression with the values of that moment.
The refusal has the command, when it succeeds: [Extract Non-capturing Lambda / IIFE with `--all`](extract-iife.md#all-occurrences), which gives:

```python
def report(a, b, log):
    add = lambda a, b: a + b
    log(add(a, b))
    a = a * 2
    log(add(a, b))
    return add(a, b)
```

## Additional occurrences

`--also RANGE` (protocol option `additionalOccurrences`, as in [Extract Constant](extract-constant.md)) replaces further occurrences with the same variable.

- Each is written the same as the selection, and is in the selection's statement or a later statement of the same block, including nested blocks.
- The selection is a literal (a number, string, bytes, `True`, `False`, `None`, `...`, a signed number, or a tuple of these), or a stable name that is not assigned [in the middle](#all-occurrences), or a lambda without default arguments that each occurrence calls at once: creating it has no effect, nothing gets hold of it, and it reads the variables that it captures when it is called.
  Other expressions, such as `price * qty`, `[]`, or a lambda that is passed on, are refused: they may run code, or give another object each time.
  An operator is treated like any other function call.
- `--allow-fewer-evaluations` (protocol option `allowFewerEvaluations`) accepts them, with a `fewer-evaluations` warning, and gives up behavior preservation: the one value is used at every occurrence, whatever evaluating it there would have given.
  A variable that the expression reads and that the function assigns or deletes in the middle, or that a generator expression may assign, is still refused; a change of an object only with `--all`.

## Text

The new statement has the indentation of the statement it precedes.
The selection may include parentheses around the expression; they stay around the new name, and the expression is copied without them.
An expression that spans lines is copied with its comments and parenthesized, so that its line breaks stay inside brackets.

## Checks

After the edit, the tool checks that the file compiles, that every other name binds to the same symbol as before, that every name in the copied expression binds as it did in the selection, and that the new name is one new local of the function, written once and read once for each occurrence.

## Naming a condition

A condition such as `isinstance(age, int) and "adult" in kinds and age >= 18` can be named when every operand that is tested again certainly gives a bool or another plain value:

- `is`, `is not`, `in`, `not in`, and `not`;
- `isinstance`, `issubclass`, `callable`, `hasattr`, `bool`, `any`, and `all`, when the name is certainly the builtin;
- literals, local variables that are only ever assigned plain values, and operations and comparisons on these.

The last operand of `and` and `or` can be anything, since it is tested once in both forms.

`first < 4` for a parameter is not proven: the `__lt__` of an object can return anything, though it is a bool for every number.
`--allow-repeated-truth-tests` (`allowRepeatedTruthTests`) names such a condition too, with the warning `truth-tested-again`.
Only an object with its own `__bool__` or `__len__` that has an effect, or changes its answer, can tell the difference.

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The new name is not an identifier, is a keyword, is not NFKC-normalized, or starts with two underscores (`invalid-identifier`).
- The function, or code nested in it, already uses the name (`name-already-used`).
- The selection is not one expression (`invalid-selection`), or it is a starred item, a slice, an assignment target, contains `:=`, a lambda, or a comprehension (except that the whole selection may be one lambda without default arguments whose body has none of these), or it is inside an f-string or template string (`expression-not-extractable`).
- The statement is not one of those above, does not start its line, or is a docstring, or is at module level or in a class body (`statement-not-supported`).
- The expression might not be evaluated exactly once (`evaluated-conditionally`).
- The expression is `and`, `or`, a chained comparison, or `not` or a conditional expression around one, and the selection or an additional occurrence is a condition (of an `if`, `elif`, `while`, `assert`, conditional expression, comprehension, or `match` guard, or a branch of a conditional expression that is one) or an operand of `and`, `or`, or `not`: Python tests such a condition by jumping, so `if a and b:` tests `a` once, where `v = a and b` tests it and `if v:` tests the `a` it kept again (`truth-test-count-changes`).
  That is accepted when nothing can see the second test, because [each operand that may decide gives a plain value](#naming-a-condition).
- Something evaluated before it in the statement is not stable, and neither is the expression; or a `:=` is evaluated before it; or a keyword argument is written before a positional one in a call around it (`evaluation-order-changes`).
- The function uses `locals()`, `vars()`, `dir()`, `eval`, or `exec`, or the workspace uses frames, which could see the new variable (`dynamic-access-possible`).

## Command

```shell
riktig-py extract-variable --experimental --workspace . --file src/order.py --range 12:12-12:23 --selection-pattern 'price \* qty' --new-name subtotal
```
