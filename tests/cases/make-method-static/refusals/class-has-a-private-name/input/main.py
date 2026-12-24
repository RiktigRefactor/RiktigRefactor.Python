class __Order:
    rate = 1

    def add(self, price):  # |add
        return self.rate + price

    def total(self):
        return self.add(1)


assert __Order().total() == 2
