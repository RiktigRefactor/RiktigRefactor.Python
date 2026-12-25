class Order:
    def total(self):  # |total
        return 3

    @property
    def label(self):
        return str(self.total())

    def lazy(self):
        def later():
            return self.total()

        return [later, lambda: self.total(), [self.total() for _ in range(2)]]


later, last, listed = Order().lazy()
assert (Order().label, later(), last(), listed) == ("3", 3, 3, [3, 3])
