import pkgutil

import shop

assert shop.Rounded().total() == 2
assert [name for _, name, _ in pkgutil.iter_modules(shop.__path__)] == ["rates"]
