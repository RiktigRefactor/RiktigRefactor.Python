def total(prices):
    return sum(prices)


class Order:
    def total(self):  # |total
        return total([1, 2])


assert Order().total() == 3
