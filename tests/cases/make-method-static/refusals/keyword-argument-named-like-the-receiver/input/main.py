class Order:
    def __init__(self, price):
        self.price = price

    def total(self, qty, **options):  # |total
        return self.price * qty + options.get("order", 0)

    def double(self):
        return self.total(2, order=1)


assert Order(5).double() == 11
