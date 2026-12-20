class Order:
    def __init__(self, price):
        self.price = price

    def total(self, qty):  # |total
        return self.price * qty

    def double(self):
        function = self.total
        return function(2)


assert Order(5).double() == 10
