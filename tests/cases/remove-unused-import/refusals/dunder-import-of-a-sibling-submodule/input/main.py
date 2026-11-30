import operator

import pkg.mod

assert operator.attrgetter("dumps")(__import__("pkg.sub").mod)
