staticmethod = lambda function: lambda *arguments: "shadowed"


class Order:
    def __init__(self, price):
        self.price = price

    def total(self, qty):  # |total
        return self.price * qty

    def double(self):
        return self.total(2)


assert Order(5).double() == 10
