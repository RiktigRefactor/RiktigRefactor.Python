class Order:
    def __init__(self, price):
        self.price = price

    def label(self):  # |label
        return f"{self.price=}"

    def show(self):
        return self.label()


assert Order(5).show() == "self.price=5"
