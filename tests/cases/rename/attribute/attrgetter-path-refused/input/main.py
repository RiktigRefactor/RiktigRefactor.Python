import operator


class Line:
    def __init__(self):
        self.quantity = 3  # |quantity

    def double(self):
        return self.quantity * 2


class Order:
    def __init__(self):
        self.line = Line()


print(operator.attrgetter("line.quantity")(Order()), Line().double())
