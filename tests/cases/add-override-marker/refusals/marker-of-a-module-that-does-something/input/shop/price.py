from shop._override import override as override


class Price:
    @override
    def __repr__(self):
        return "price"

    def total(self):
        return 1
