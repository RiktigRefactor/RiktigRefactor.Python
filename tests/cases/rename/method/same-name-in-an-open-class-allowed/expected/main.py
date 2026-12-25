class Order:
    def amount(self):
        return 3


class Bill:
    def total(self):
        return 4

    def label(self):
        return self.total()


assert [kind().label() for kind in [Bill]] + [Order().amount()] == [4, 3]
