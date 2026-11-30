import operator
from importlib import import_module as load

x = 5  # |x
assert operator.attrgetter("x")(load(__name__)) == 5
