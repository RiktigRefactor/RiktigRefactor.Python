def amount():
    return 4


class Order:
    def total(self):  # |total
        return 3

    price = amount()


assert Order().price == 4
