def describe(order, number):  # |describe
    return f"order {number}"


class Order:
    def text(self):
        return describe(self, 1)
