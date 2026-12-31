from . import loaded
from .price import Price
from ._override import override


class Rounded(Price):
    @override
    def total(self):
        return 2


loaded.append("rounded")
