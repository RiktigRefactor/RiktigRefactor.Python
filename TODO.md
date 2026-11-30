# To do

## Open decisions

- Whether to keep assuming that a name computed at run time does not reach a module global through a module object (see [limitations](docs/limitations.md#module-objects-from-strings)).

## Remaining work

- Extract Variable refuses a new name that the function already uses (`name-already-used`), so it cannot give each branch the same `cost = ...; res["cost"] = cost` that Consolidate duplicate conditional fragments needs; the `lift-pass-cost` kata starts after that step.
  Allowing it when the new variable is assigned before every read in the branch, and is not read elsewhere before being reassigned, would close the chain.
- Add places to try Consolidate duplicate conditional fragments and Move statement into branches to RiktigRefactor.FuzzTesting.
