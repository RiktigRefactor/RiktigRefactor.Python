class Order:
    def __init__(self, prices: "list[int]"):
        self.prices = prices

    def total(self) -> int:  # |total
        return sum(self.prices)


class GiftOrder(Order):
    def total(self) -> int:
        return 0


class Invoice:
    def total(self) -> int:
        return 100
