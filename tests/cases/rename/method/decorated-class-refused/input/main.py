def count_methods(cls):
    cls.longest = max(len(n) for n in list(cls.__dict__) if not n.startswith("_"))
    return cls


@count_methods
class Order:
    def total(self):  # |total
        return 3


assert Order.longest == 5
