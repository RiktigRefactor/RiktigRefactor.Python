import importlib

import helper

assert helper.parse("[1]") == [1]
module = importlib.import_module("hel" + "per")
assert "du" + "mps" in vars(module)
