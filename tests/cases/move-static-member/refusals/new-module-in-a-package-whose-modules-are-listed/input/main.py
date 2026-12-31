import importlib
import pkgutil

import plug

names = [
    importlib.import_module("plug." + name).NAME
    for _, name, _ in pkgutil.iter_modules(plug.__path__)
]
assert names == ["a"]
