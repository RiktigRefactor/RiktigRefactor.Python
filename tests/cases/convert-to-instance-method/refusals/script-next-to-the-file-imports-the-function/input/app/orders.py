def describe(order, number):  # |describe
    return "order {}".format(number)


class Order:
    def text(self):
        return describe(self, 1)
