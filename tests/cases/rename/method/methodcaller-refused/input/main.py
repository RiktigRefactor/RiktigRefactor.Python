import operator


class Order:
    def total(self):  # |total
        return 3


assert operator.methodcaller("total")(Order()) == 3
