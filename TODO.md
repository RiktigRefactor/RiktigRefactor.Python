# To do

## Bugs

- Remove unused import treats `__import__("a.b")` as reaching only `a.b` and the packages that hold it, but the call returns `a`, so every module under `a` is reachable.
  With `from json import dumps` and `x = 1` in `pkg/mod.py`, and a `main.py` that runs `import pkg.mod` and then `operator.attrgetter("dumps")(__import__("pkg.sub").mod)`, removing `dumps` is accepted and the program then raises `AttributeError`.
  The fix is to take the literal-name shortcut in `_module_object_by_name_can_reach` for `importlib.import_module` only.

## Open decisions

- Whether to keep assuming that a name computed at run time does not reach a module global through a module object (see [limitations](docs/limitations.md#module-objects-from-strings)).
