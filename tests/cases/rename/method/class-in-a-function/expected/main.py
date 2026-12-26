def totals(price):
    class Order:
        def amount(self):
            return price

        def label(self):
            return str(self.amount())

    class Gift(Order):
        def amount(self):
            return 0

    return Order().label(), Gift().label(), Order().amount()


assert totals(3) == ("3", "0", 3)
assert totals(4) == ("4", "0", 4)
