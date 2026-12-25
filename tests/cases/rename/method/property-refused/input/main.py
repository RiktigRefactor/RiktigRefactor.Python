class Order:
    @property
    def total(self):  # |total
        return 3


assert Order().total == 3
