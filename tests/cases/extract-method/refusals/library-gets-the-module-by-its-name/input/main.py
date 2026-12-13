import pydoc

module, _ = pydoc.resolve("prices")
names = [name for name in vars(module) if name[0] != "_"]

assert names == ["price"]
