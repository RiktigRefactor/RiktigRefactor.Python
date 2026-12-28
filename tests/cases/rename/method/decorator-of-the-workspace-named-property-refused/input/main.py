def property(function):
    return function.__name__


class Order:
    @property
    def total(self):  # |total
        return 3


assert Order().total == "total"
