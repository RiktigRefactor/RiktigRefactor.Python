import inspect


class Order:
    @property
    def total(self, count: int = 1):  # |count
        return count


assert inspect.signature(Order.total.fget).parameters["count"].annotation is int
