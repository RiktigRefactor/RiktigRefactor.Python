from shop.price import Price
from shop._override import override


class Rounded(Price):
    @override
    def total(self):
        return 2


assert Rounded().total() == 2 and repr(Rounded()) == "price"
