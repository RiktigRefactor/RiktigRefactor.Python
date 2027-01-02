import importlib
import os

import shop

plugins = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plugins")
for file in os.listdir(plugins):
    if file.endswith(".py"):
        importlib.import_module("shop." + file[: -len(".py")])
assert shop.price(4) == 9
