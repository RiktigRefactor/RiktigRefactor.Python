class Order:
    @property
    def total(self):  # |total
        return 3


class Discounted(Order):
    @property
    def total(self):
        return super().total - 1


assert Discounted().total == 2
