FAST = True


class Order:
    if FAST:
        def total(self):  # |total
            return 3


assert Order().total() == 3
