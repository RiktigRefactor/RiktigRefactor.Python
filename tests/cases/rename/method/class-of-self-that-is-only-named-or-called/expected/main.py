class Order:
    def amount(self):
        return 3

    def label(self):
        return f"{self.__class__.__name__} {self.amount()}"

    def again(self):
        return type(self)()


assert Order().label() == "Order 3"
assert isinstance(Order().again(), Order)
