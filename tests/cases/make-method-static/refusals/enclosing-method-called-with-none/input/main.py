class Order:
    def name(self):  # |name
        return "none" if self is None else "order"

    def describe(self):
        return self.name()


try:
    described = Order.describe(None)
except AttributeError:
    described = "failed"
assert described == "failed"
assert Order().describe() == "order"
