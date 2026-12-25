def extend(base):
    class Extended(base):
        def total(self):
            return 5

    return Extended


class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()

    @classmethod
    def extended(cls):
        return extend(cls)


assert Order.extended()().label() == 5
