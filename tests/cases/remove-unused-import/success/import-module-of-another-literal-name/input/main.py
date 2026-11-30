import importlib

import helper

assert helper.parse("[1]") == [1]
assert importlib.import_module("json").loads("2") == 2
