class Order:
    value = 3

    @property
    def total(self):  # |total
        return self.value


class Open(Order):
    @Order.total.setter
    def total(self, value):
        self.value = value


order = Open()
order.total = 5
assert order.total == 5
