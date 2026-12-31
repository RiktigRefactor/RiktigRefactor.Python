from shop.tests._override import override


class Price:
    @override
    def __repr__(self):
        return "price"

    def total(self):
        return 1
