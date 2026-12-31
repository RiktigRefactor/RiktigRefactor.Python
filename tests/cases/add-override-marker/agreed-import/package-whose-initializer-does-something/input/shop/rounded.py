from . import loaded
from .price import Price


class Rounded(Price):
    def total(self):  # |total
        return 2


loaded.append("rounded")
