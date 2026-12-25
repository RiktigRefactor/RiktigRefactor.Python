from operator import methodcaller


class Order:
    def total(self):  # |total
        return 3


name = "".join(["to", "tal"])
assert methodcaller(name)(Order()) == 3
