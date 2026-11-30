import importlib

y = 5
assert importlib.import_module(__name__).__dict__ is not None and y == 5
