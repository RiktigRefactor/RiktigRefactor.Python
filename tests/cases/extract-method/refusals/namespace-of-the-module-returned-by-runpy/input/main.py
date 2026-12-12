import runpy

names = runpy.run_module("prices")

assert names["price"](4) == 9
assert [name for name in names if not name.startswith("__")] == ["price"]
