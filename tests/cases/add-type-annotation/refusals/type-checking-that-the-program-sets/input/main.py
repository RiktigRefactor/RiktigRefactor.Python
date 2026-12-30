import sys
import typing

typing.TYPE_CHECKING = True

import names

assert names.name_of(1) == "int"
assert "shop" not in sys.modules
