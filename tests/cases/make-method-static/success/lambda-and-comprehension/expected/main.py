class Order:
    def __init__(self, price):
        self.price = price

    @staticmethod
    def total(order, qty):
        return order.price * qty

    def totals(self, quantities):
        return [Order.total(self, q) for q in quantities]

    def sorted_by_total(self, quantities):
        return sorted(quantities, key=lambda q: -Order.total(self, q))

    def lazy(self):
        return (lambda: self.price + Order.total(self, 1))()


assert Order(5).totals([1, 2]) == [5, 10]
assert Order(5).sorted_by_total([1, 3, 2]) == [3, 2, 1]
assert Order(5).lazy() == 10
