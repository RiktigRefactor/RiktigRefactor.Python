import operator

x = 5  # |x
assert operator.attrgetter("x")(__import__(__name__)) == 5
