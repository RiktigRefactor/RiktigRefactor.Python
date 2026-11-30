import operator
import sys

x = 5  # |x
module = sys.modules[__name__]
assert operator.attrgetter("x")(module) == 5
