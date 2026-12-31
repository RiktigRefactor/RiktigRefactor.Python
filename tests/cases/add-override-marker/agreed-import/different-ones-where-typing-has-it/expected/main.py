from shop.price import Price
from typing import override


class Rounded(Price):
    @override
    def total(self):
        return 2


assert Rounded().total() == 2 and repr(Rounded()) == "price"
