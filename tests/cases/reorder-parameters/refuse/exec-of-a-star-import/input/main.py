namespace = {}
exec("from lib import *", namespace)
assert namespace["subtract"](5, 3) == 2
