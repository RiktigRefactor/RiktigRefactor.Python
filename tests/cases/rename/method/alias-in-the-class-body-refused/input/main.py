class Order:
    def total(self):  # |total
        return 3

    price = total


assert Order().price() == 3
