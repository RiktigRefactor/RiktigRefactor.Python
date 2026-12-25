class Stub:
    def total(self):
        return 5


class Labeled:
    def __get__(self, order, kind):
        return kind.label(Stub())


class Order:
    shown = Labeled()

    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


assert Order().shown == 5
