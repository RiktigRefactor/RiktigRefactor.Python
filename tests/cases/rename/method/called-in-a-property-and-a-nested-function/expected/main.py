class Order:
    def amount(self):
        return 3

    @property
    def label(self):
        return str(self.amount())

    def lazy(self):
        def later():
            return self.amount()

        return [later, lambda: self.amount(), [self.amount() for _ in range(2)]]


later, last, listed = Order().lazy()
assert (Order().label, later(), last(), listed) == ("3", 3, 3, [3, 3])
