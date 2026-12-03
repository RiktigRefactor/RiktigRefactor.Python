def twice(function):
    return lambda *arguments: function(*arguments) * 2


class Order:
    def __init__(self, price):
        self.price = price

    @twice
    def total(self, qty):  # |total
        return self.price * qty

    def double(self):
        return self.total(2)


assert Order(5).double() == 20
