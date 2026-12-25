def total(prices):
    return sum(prices)


class Order:
    def amount(self):
        return total([1, 2])


assert Order().amount() == 3
