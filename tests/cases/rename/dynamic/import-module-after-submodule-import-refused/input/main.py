import importlib.util
import operator

x = 5  # |x
assert operator.attrgetter("x")(importlib.import_module(__name__)) == 5
