class Order:
    def amount(self):
        return 3


order = Order()
print(type(order))
assert type(order) == type(Order()) and type(order).__name__ == "Order"
assert order.amount() == 3
