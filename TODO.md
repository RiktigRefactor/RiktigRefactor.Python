# To do

## Open decisions

- Whether to keep assuming that a name computed at run time does not reach a module global through a module object (see [limitations](docs/limitations.md#module-objects-from-strings)).

## Remaining work

- Unroll loop reports `internal-verification-failed` when re-indenting would change an expression split across lines inside a template string or a self-documenting f-string; it should refuse with a precondition.
  Pull request #30 covers only the lines of triple-quoted template strings; pull request #29 adds `check_reindented_copy_means_the_same`, which could be shared.
- Specification pull request #34 does not mention that Move statement into branches and Consolidate duplicate conditional fragments refuse when re-indenting would change a statement, or that Move statement into branches refuses before a later `global` or `nonlocal`.
