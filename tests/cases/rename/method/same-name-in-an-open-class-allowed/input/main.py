class Order:
    def total(self):  # |total
        return 3


class Bill:
    def total(self):
        return 4

    def label(self):
        return self.total()


assert [kind().label() for kind in [Bill]] + [Order().total()] == [4, 3]
