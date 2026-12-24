class Order:
    def discount(self, price):  # |discount
        return price

    def total(self):
        return self.discount(10)
