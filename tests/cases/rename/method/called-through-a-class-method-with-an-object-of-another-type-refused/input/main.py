class Stub:
    def total(self):
        return 5


class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()

    @classmethod
    def show(cls, item):
        return cls.label(item)


assert Order.show(Stub()) == 5
