class Order:
    def total(self):  # |total
        return 3

    def total(self, more=0):
        return 4


assert Order().total() == 4
