class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


class Stub:
    def total(self):
        return 5


find_type = type
assert find_type(Order()).label(Stub()) == 5
