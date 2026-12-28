class Order:
    @property
    def total(self):  # |total
        return 3


class Free(Order):
    total = 0


assert Free().total == 0
