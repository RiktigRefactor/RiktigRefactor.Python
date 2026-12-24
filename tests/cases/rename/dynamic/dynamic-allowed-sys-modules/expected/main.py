import sys

y = 5
sys.modules["other_name_of_main"] = sys.modules[__name__]
assert y == 5
