import collections
from typing import Mapping
from _override import override


class Prices(collections.OrderedDict):
    def __missing__(self, key):
        return 0

    @override
    def copy(self):
        return "copy"

    @override
    def __repr__(self):
        return "Prices"

    def total(self):
        return sum(self.values())


assert (Prices(a=1).copy(), repr(Prices()), Prices(a=1).total()) == ("copy", "Prices", 1)
assert Prices()["a"] == 0 and Mapping
