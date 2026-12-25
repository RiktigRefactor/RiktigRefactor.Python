class Order:
    @classmethod
    def amount(cls):
        return cls.unit() * 2

    @staticmethod
    def unit():
        return 3

    @classmethod
    def twice(cls):
        return cls.amount() + Order.amount()

    def label(self):
        return str(self.amount())


assert Order.twice() == 12
assert Order.amount() == 6
assert Order().label() == "6"
total = Order.amount
assert total() == 6
