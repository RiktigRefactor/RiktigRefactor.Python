class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return str(self.total())


for kind in [Order]:
    assert kind().label() == "3"
