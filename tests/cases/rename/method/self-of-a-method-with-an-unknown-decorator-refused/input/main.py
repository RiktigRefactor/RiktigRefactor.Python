def with_stub(function):
    return lambda self: function(Stub())


class Stub:
    def total(self):
        return 5


class Order:
    def total(self):  # |total
        return 3

    @with_stub
    def label(self):
        return self.total()


assert Order().label() == 5
