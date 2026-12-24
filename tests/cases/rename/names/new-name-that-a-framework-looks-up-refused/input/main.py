import importlib

plugin = importlib.import_module("rou" + "tes")
assert not hasattr(plugin, "include" + "me")
