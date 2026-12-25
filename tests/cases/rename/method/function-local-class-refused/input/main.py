def make():
    class Order:
        def total(self):  # |total
            return 3

    return Order()


assert make().total() == 3
