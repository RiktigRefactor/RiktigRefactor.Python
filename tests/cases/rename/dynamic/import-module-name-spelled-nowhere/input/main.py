import importlib

x = 5  # |x
assert importlib.import_module("operator").add(x, 1) == 6
