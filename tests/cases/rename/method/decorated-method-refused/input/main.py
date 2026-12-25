def named(function):
    return lambda self: function.__name__


class Order:
    @named
    def total(self):  # |total
        return 3


assert Order().total() == "total"
