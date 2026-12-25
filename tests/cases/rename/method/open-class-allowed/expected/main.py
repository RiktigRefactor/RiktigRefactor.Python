class Order:
    def amount(self):
        return 3

    def label(self):
        return str(self.amount())


for kind in [Order]:
    assert kind().label() == "3"
