class Order:
    def total(self):  # |total
        return 3

    cost = property(total)


assert Order().cost == 3
