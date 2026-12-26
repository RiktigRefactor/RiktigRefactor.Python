class OrderError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code_of_order = code

    def total(self):  # |total
        return self.code_of_order

    def __str__(self):
        return "code " + str(self.total())


class LateError(OrderError):
    def total(self):
        return -1


found = []
try:
    raise OrderError(3)
except (LateError, OrderError) as caught:
    found.append(str(caught))
try:
    raise LateError(4) from None
except LateError as caught:
    found.append(str(caught))
assert found == ["code 3", "code -1"]
