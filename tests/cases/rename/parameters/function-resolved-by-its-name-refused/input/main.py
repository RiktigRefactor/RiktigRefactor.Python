import pkgutil

import lib

assert pkgutil.resolve_name("lib:double")(x=2) == lib.double(2)
