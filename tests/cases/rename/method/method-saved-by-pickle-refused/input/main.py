import pickle


class Order:
    def total(self):  # |total
        return 3


order = Order()
assert b"total" in pickle.dumps(order.total)
