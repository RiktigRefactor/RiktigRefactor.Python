from . import loaded
from ._override import override


class Price:
    @override
    def __repr__(self):
        return "price"

    def total(self):
        return 1


loaded.append("price")
