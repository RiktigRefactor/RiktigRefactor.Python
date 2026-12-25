class Order:
    def __init__(self, price):
        self.price = price

    def __new__(cls, price):
        return super().__new__(cls)

    @classmethod
    def free(cls):
        return cls(0)

    def total(self):  # |total
        return self.price

    def label(self):
        return str(self.total())


assert Order.free().label() + Order(2).label() == "02"
