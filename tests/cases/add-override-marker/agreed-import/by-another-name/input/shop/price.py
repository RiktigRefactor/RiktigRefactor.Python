from shop._override import override as overrides


class Price:
    @overrides
    def __repr__(self):
        return "price"

    def total(self):
        return 1
