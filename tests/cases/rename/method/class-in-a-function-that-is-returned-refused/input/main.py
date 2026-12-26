def make():
    class Order:
        def total(self):  # |total
            return 1

        def label(self):
            return self.total()

    return Order


class Special(make()):
    def total(self):
        return 2


assert Special().label() == 2
