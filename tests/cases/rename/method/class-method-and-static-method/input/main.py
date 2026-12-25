class Order:
    @classmethod
    def total(cls):  # |total
        return cls.unit() * 2

    @staticmethod
    def unit():
        return 3

    @classmethod
    def twice(cls):
        return cls.total() + Order.total()

    def label(self):
        return str(self.total())


assert Order.twice() == 12
assert Order.total() == 6
assert Order().label() == "6"
total = Order.total
assert total() == 6
