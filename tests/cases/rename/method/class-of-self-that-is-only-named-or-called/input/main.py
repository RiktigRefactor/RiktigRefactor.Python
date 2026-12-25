class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.__class__.__name__ + " " + str(self.total())

    def again(self):
        return type(self)()


assert Order().label() == "Order 3"
assert isinstance(Order().again(), Order)
