from lib import *

[found] = [value for name, value in list(globals().items()) if name[:4] == "help"]
assert found() == 1
