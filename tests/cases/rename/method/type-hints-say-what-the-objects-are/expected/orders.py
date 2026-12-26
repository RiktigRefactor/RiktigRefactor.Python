class Order:
    def __init__(self, prices: "list[int]"):
        self.prices = prices

    def amount(self) -> int:
        return sum(self.prices)


class GiftOrder(Order):
    def amount(self) -> int:
        return 0


class Invoice:
    def total(self) -> int:
        return 100
