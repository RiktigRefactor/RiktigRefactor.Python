class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


Kind = Order.mro()[0]

class Special(Kind):
    def total(self):
        return 5


assert Special().label() == 5
