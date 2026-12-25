class Order:
    __slots__ = ("price",)

    def total(self):  # |total
        return 3


assert Order().total() == 3
