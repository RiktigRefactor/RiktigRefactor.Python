import importlib
import pkgutil

import catalog

for extension in pkgutil.iter_modules(catalog.__path__):
    importlib.import_module("catalog." + extension.name)
assert catalog.price(4) == 9
