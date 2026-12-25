class Stub:
    def total(self):
        return 5


class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


assert Order.label(Stub()) == 5
