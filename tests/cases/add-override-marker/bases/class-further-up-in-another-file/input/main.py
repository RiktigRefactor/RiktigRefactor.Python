import shop.prices
from shop import Taxed
from shop._override import override


class Rounded(shop.prices.Taxed):
    def total(self):  # |total
        return 2


assert Rounded().total() == 2 and Taxed().total() == 1
