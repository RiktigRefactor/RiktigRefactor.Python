def extracted(subtotal, discount):
    if subtotal < discount:
        return 0
    return subtotal - discount

class Order:
    def __init__(self, items):
        self.items = items

    def total(self, discount):
        subtotal = sum(self.items)
        return extracted(subtotal, discount)


assert Order([5, 6]).total(1) == 10
assert Order([5, 6]).total(20) == 0
