class OrderError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code_of_order = code

    def amount(self):
        return self.code_of_order

    def __str__(self):
        return "code " + str(self.amount())


class LateError(OrderError):
    def amount(self):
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
