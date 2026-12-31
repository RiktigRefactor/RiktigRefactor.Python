from shop.price import Price
from shop._override import override as overrides


class Rounded(Price):
    @overrides
    def total(self):
        return 2


assert Rounded().total() == 2 and repr(Rounded()) == "price"
