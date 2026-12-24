import pkgutil

assert pkgutil.resolve_name("shop:subtract")(5, 3) == 2
