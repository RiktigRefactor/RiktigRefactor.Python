import importlib

x = 5  # |x
assert importlib.import_module(__name__).__dict__ is not None and x == 5
