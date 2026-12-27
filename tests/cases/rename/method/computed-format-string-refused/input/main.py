class Order:
    def total(self):  # |total
        """The total."""


class Invoice:
    def __init__(self):
        self.order = Order()


name = "to" + "tal"
text = ("{0.order." + name + ".__doc__}").format(Invoice())
assert text == "The total."
