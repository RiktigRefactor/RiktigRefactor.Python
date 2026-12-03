class Order:
    def __init__(self, price):
        self.price = price

    def total(self, qty):  # |total
        return self.price * qty

    def totals(self, quantities):
        return [self.total(q) for q in quantities]

    def sorted_by_total(self, quantities):
        return sorted(quantities, key=lambda q: -self.total(q))

    def lazy(self):
        return (lambda: self.price + self.total(1))()


assert Order(5).totals([1, 2]) == [5, 10]
assert Order(5).sorted_by_total([1, 3, 2]) == [3, 2, 1]
assert Order(5).lazy() == 10
