# Reorder Parameters

Changes the order of a function's parameters (Change Signature), and updates every call so that each argument still reaches the same parameter.
The cursor is on the function's name; `--parameters` gives all names in the new order.
Comments move with their parameter or argument, or all stay, with the warning `comment-not-moved`.

## What happens to a call

Each call gets the first of these that is safe:

1. The positional arguments change places, when evaluation order cannot matter.
1. The arguments keep their order, and those from the first moved one are passed by keyword.
1. With `--allow-evaluation-order-changes`, they change places anyway, with the warning `evaluation-order-changed`.
   Only calls with arguments that cannot be passed by keyword can need this (positional-only, before `*args`, or private names).
1. The refactoring is refused.

## When the order cannot matter

Of two arguments that change places, one must be stable: no effect, cannot fail, and cannot be changed by the other.
These are literals, lambdas without defaults, tuples and lists of stable expressions, parameters never assigned again, certainly bound locals that only the function assigns, module names bound once that nothing else can set, and builtins that nothing replaces.
The same rule holds for defaults and evaluated annotations, without any option.

## What is accepted

A `def` or `async def`, not a method or decorated, whose every call can be found: by name, by an imported name, or as `module.function(...)`.
A parameter cannot move across `/`, `*`, or `*args`.

## What is refused

- An order that is incomplete, unchanged, or not a valid declaration.
- A call may be missed: the function is bound twice, used as a value, or imported by a star import of an outside module.
- Code may name the function by its spelling or see the order of its parameters (`locals`, `vars`, `eval`, frames, `getattr`, `mock.patch`, doctests, strings, `pickle`).
- The name may mean something else when a call runs, or a framework or build file calls it by name.
- A call unpacks arguments, does not match, passes a private name by keyword, or has visible source text (f-string `=`, template string, annotation).
- A type comment gives the types in parameter order.

The tool re-parses, compiles, re-binds, and checks that only parameters and arguments changed and that each argument fills the same parameter.

## Limitations

- The workspace is taken to be the whole program; a public function gets the warning [`visible-outside-workspace`](limitations.md#visible-outside-the-workspace), and a call from outside would pass wrong values.
- Reading the signature of an object that `gc` gives is not seen.
- The order of `__del__` of parameter values at return can change.
- Parameter descriptions in a docstring keep their order.
