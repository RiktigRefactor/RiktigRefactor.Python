import lib
from lib import *

assert [getattr(lib, name)() for name in lib.__all__] == [1]
assert len(getattr(lib, "__all__")) == 1
assert hasattr(lib, "__all__")
assert "other" not in lib.__all__
assert helper() == 1
