class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()

    def kind(self):
        return __class__


class Stub:
    def total(self):
        return 5


assert Order().kind().label(Stub()) == 5
