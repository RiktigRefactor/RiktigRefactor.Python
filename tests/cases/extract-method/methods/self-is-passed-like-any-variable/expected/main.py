def add_item(price, quantity, self):
    cost = price * quantity
    self.items.append(cost)
    self.total += cost
    return cost

class Cart:
    def __init__(self):
        self.items = []
        self.total = 0

    def add(self, price, quantity):
        cost = add_item(price, quantity, self)
        return cost


cart = Cart()
assert cart.add(2, 3) == 6
assert cart.items == [6] and cart.total == 6
