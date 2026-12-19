import types


class Line:
    def __init__(self):
        self.quantity = 3  # |quantity

    def double(self):
        return self.quantity * 2


print(type(Line()).double(types.SimpleNamespace(quantity=5)))
