import importlib

x = 5  # |x
assert not hasattr(importlib.import_module(__name__), "y")
