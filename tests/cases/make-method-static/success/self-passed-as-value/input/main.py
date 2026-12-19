def describe(thing):
    return f"price {thing.price}"


class Order:
    def __init__(self, price):
        self.price = price

    def label(self):  # |label
        return describe(self)

    def show(self):
        return self.label()


assert Order(5).show() == "price 5"
