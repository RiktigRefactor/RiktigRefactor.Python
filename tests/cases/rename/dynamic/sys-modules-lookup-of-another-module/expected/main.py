import sys

import lib

assert "json" in sys.modules or lib.twice(2) == 4
assert sys.modules.get("no_such_module") is None
