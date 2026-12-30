import inspect


class Order:
    @property
    def total(self, count: int = 1):  # |count
        return count


assert str(inspect.signature(Order.total.fget)) == "(self, count: int = 1)"
