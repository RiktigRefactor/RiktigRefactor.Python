# The semantic model

For the agents that write refactorings; the code is in `src/riktigrefactor/semantics.py`, and its classes document their fields.

`analyze_workspace(workspace)` returns a `WorkspaceBindings` with every identifier occurrence, each bound to a `Symbol` `(kind, module, scope path, name)`.
Names are NFKC-normalized and mangled.
A scope path is offset-based, so symbols compare between the texts before and after edits.
Where a class namespace is looked up before an outer scope, the occurrence lists the fallback in `alternatives`; treat it as a reference to all of them.

## Names and origins

An import that certainly binds a name makes it an alias, which `origin_of` follows.
A builtin is one symbol however it is reached (`getattr`, `builtins.getattr`), but that is its origin: an imported name's own symbol is a `BINDING`, and the `getattr` in `builtins.getattr` an `ATTRIBUTE`.
So never compare `occurrence.symbol` or `node.id` to find a builtin; ask for the origin.

## What a name can mean

`name_meanings.py` is the one place that follows a name or dotted path, through imports, star imports, submodules, and code that sets module attributes.
Code that needs a proof asks what a name certainly is: `meanings.of_expression(file, node).certain`, `is_certainly`, or `origin_of`.
Code that looks for every use asks what names can be: `occurrences_with_origin`, `possible_origins_of`, or `bindings_that_may_give`.

## Uses of a function of Python

Never recognize a function, module, or list of Python, such as `getattr` or `sys.path`, by how it is spelled.

| Question | Call |
|---|---|
| Where may the program use one of these, which makes the change unsafe? | `meanings.uses_of(SuspectPaths("builtins.getattr", "sys.path"))` |
| What is this name for certain, which makes the change safe? | `meanings.of_expression(file, node).certain`, or `origin_of_expression` outside the workspace |

`uses_of` finds each path however the program reaches it, but does not follow variables.
`use.call` is `None` for anything but a call, such as `other = vars`: then any code may do what the function does, so refuse unless the place itself is harmless.
For particular code, such as a function body, ask `suspect_used_by` in `suspect_calls.py` about each node; it also finds calls of what may hold such a function, and calls that get it as an argument, as `map(other, items)` does.
A computed attribute name on a module used as a value is a [limitation](limitations.md).

## Verification

`verification.verify_edits` applies the edits to a copy, compiles it, and checks that every occurrence binds to the same symbol as before and no two symbols merge.
With `edited_regions_are_rewritten=True` the refactoring must check those regions itself.
It raises `RefusalError` with `internal-verification-failed`.

`ModuleBindings.dynamic_name_uses` lists constructs that use names by spelling; a refactoring decides which make it refuse.
