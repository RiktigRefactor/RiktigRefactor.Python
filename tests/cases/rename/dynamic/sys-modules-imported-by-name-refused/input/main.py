import operator
from sys import modules as loaded

x = 5  # |x
assert operator.attrgetter("x")(loaded[__name__]) == 5
