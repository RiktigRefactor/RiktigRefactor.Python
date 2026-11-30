import importlib

y = 5
assert importlib.import_module("operator").add(y, 1) == 6
