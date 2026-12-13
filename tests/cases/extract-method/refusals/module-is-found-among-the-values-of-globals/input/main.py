import types

import prices

for value in list(globals().values()):
    if isinstance(value, types.ModuleType) and value.__name__ == "prices":
        names = [name for name in vars(value) if name[0] != "_"]

assert names == ["price"]
