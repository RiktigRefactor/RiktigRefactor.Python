class Order:
    def store(self, price):
        self.prices.append(price)


def update(order, prices):
    before = sum(prices)  # [sum(prices)]
    order.prices = prices
    order.store(4)
    return before, sum(prices)


assert update(Order(), [3]) == (3, 7)
