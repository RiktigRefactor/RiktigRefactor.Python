# The semantic model

For the agents that write refactorings; the code is in `src/riktigrefactor/semantics.py`.

`analyze_workspace(workspace)` returns a `WorkspaceBindings`, cached on the workspace.
It holds every identifier occurrence in the workspace.

- An `Occurrence` has its file, its exact span (`start_offset`, `end_offset` in `SourceFile.text`), its `source_name` as written, its `role`, its `scope`, the `ast` `node`, the `symbol` it binds to, and `alternatives`.
  Where the role says what the node is, ask for it as `attribute_node`, `expression_node`, `function_node`, `import_node`, or `parameter_node`, which have its type.
- A `Symbol` is `(kind, module, scope path, name)`.
  Module-level names have an empty scope path.
  A scope path is a tuple of `ScopeKey(kind, start_offset)`, so symbols stay comparable between the texts before and after edits.
  `Symbol.name` is NFKC-normalized and mangled (`__x` in class `C` is `_C__x`).
- `SymbolKind`: `BINDING` (a variable, parameter, function, class, or import alias), `BUILTIN` (see [builtins](#builtins)), `MODULE` (a workspace module), `EXTERNAL` (a module or a name imported from outside the workspace), `UNRESOLVED_NAME`, `ATTRIBUTE` (an attribute of anything that is not a workspace module; all attributes with one spelling are one symbol), `KEYWORD_OF_BUILTIN`, and `KEYWORD_OF_UNKNOWN_CALLEE`.
- Where a name is looked up in a class namespace first and an outer scope second (class bodies; annotation and type-parameter scopes inside classes), the occurrence binds to the class symbol and lists the fallback in `alternatives`.
  A refactoring must treat such an occurrence as a reference to all of them.

Queries on `WorkspaceBindings`: `occurrences_in_file`, `occurrences_at_cursor(path, offset)`, `occurrences_of(symbol)`, `binding_occurrences_of(symbol)`, `origin_of(symbol)`, `occurrences_with_origin(origin)`, `dynamic_name_uses()`, and per module `modules[key].scope_of(node)`.

## Imports

A name that an import [certainly](#what-a-name-can-mean) binds is an alias of what it imports: `origin_of` follows aliases.
In `from m import x` the span of `x` has two occurrences: `IMPORT_SOURCE_NAME` (a reference to `m.x`) and `IMPORT_BINDING` (the local name).
With `as`, they have different spans.
A name with any other binding, or imports of different things, is not an alias.

## Builtins

A builtin is one symbol, `Symbol(BUILTIN, "", (), "getattr")`, whether the program writes `getattr`, imports it from `builtins` under any name, or reads `builtins.getattr` or `__builtins__.getattr`, also through a module of the workspace.
`member_outside_the_workspace` in `name_meanings.py` decides this.
The module `builtins` itself is `EXTERNAL`, and so is a member of it that the running Python has no builtin for, such as one that the program adds.

This is about what a name leads to, its origin.
The occurrence itself keeps its own symbol: an imported name is a `BINDING`, and `getattr` in `builtins.getattr` is an `ATTRIBUTE`.
So a check for `BUILTIN` on `occurrence.symbol` sees only bare names, and one that compares `node.id` sees only their spelling.
Ask for the origin instead, and take the name from it.

A copy of a builtin is made when the import runs, which may be after code replaced the builtin.

## What a name can mean

`name_meanings.py` is the one place that follows a name, or a dotted path such as `package.module.function`, to a module, function, or class.
A `Meaning` has every symbol that the name can be (`possible`), and whether it can also be something unknown (`is_open`).
Its `certain` symbol is the only one, if there is only one and nothing unknown.

These can give a name its value:

- every statement that binds it in its scope, and in a class body also the scope around the class, depending on what has run before;
- a star import whose module may have the name, unless the name is bound after it and not read in between;
- a submodule that some file imports, which is also an attribute of its package, and `__getattr__` of the package where the submodule may not be imported yet;
- code elsewhere that sets names of the module (`module.name = x`, `setattr`, `globals()`), where it spells the name or computes one.

Code that needs a proof asks for what the name certainly is: `meanings.of_expression(file, node).certain`, `is_certainly`, or `origin_of`.
Code that looks for everything that may use a symbol asks for what names can be: `occurrences_with_origin`, `possible_origins_of`, or `bindings_that_may_give`.
An attribute of something that may or may not be a workspace module is an `ATTRIBUTE`, and lists the members that it can be in `alternatives`.

## Verification

`verification.verify_edits(workspace, edits, renamed_symbols=...)` applies the edits to a copy, re-parses and compiles it, analyzes it, and checks that every occurrence binds to the same symbol as before (mapping offsets through the edits, and renaming the symbols in `renamed_symbols`).
It also fails when two symbols would merge.
Refactorings that rewrite the edited code freely pass `edited_regions_are_rewritten=True` and must check those regions themselves.
It returns the new workspace or raises `RefusalError` with `internal-verification-failed`.

## Dynamic name uses

`ModuleBindings.dynamic_name_uses` lists constructs that use names by spelling: `star-import`, `dunder-all`, `dynamic-builtin` (`eval`, `exec`, `globals`, `locals`, `vars`, `getattr`, and so on), `dunder-dict`, and `keyword-unpacking-call`.
A refactoring decides which of them make it refuse.
