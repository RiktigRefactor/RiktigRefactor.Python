import importlib
import pkgutil

import shop

for plugin in pkgutil.iter_modules(shop.__path__):
    importlib.import_module("shop." + plugin.name)
assert shop.price(4) == 9
