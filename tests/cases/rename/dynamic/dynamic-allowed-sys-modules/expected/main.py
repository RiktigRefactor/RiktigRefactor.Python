import sys

y = 5
assert sys.modules[__name__] is not None and y == 5
