def totals(price):
    class Order:
        def total(self):  # |total
            return price

        def label(self):
            return str(self.total())

    class Gift(Order):
        def total(self):
            return 0

    return Order().label(), Gift().label(), Order().total()


assert totals(3) == ("3", "0", 3)
assert totals(4) == ("4", "0", 4)
