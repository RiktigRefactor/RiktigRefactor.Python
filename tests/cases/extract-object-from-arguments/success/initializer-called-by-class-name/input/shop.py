class Order:
    def __init__(self, sku, price, qty=1):  # |__init__
        super().__init__()
        self.line = [sku, price * qty]

    def doubled(self):
        return Order(self.line[0], self.line[1], 2)
