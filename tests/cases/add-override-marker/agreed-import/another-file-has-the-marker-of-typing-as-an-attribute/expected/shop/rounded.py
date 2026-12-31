from shop.other import Price
from shop._override import override


class Rounded(Price):
    @override
    def total(self):
        return 2
