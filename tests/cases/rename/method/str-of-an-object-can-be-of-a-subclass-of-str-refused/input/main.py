class Name(str):
    def total(self):  # |total
        return 1


class Order:
    def __str__(self):
        return Name("order")


name = str(Order())
assert name.total() == 1
