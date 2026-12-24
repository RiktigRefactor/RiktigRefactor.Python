import sys

x = 5  # |x
sys.modules["other_name_of_main"] = sys.modules[__name__]
assert x == 5
