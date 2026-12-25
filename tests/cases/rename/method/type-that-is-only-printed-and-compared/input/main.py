class Order:
    def total(self):  # |total
        return 3


order = Order()
print(type(order))
assert type(order) == type(Order()) and type(order).__name__ == "Order"
assert order.total() == 3
