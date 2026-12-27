class Order:
    @property
    def amount(self):
        return 3


class Discounted(Order):
    @property
    def amount(self):
        return super().amount - 1


assert Discounted().amount == 2
