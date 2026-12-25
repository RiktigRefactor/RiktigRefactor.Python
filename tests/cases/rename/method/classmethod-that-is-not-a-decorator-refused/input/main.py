class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()

    kind = classmethod(lambda cls: cls)


Kind = Order.kind()

class Special(Kind):
    def total(self):
        return 5


assert Special().label() == 5
