class Bill:
    def total(self):
        return 4


class Order:
    def __new__(cls):
        return Bill()

    def total(self):  # |total
        return 3


assert Order().total() == 4
