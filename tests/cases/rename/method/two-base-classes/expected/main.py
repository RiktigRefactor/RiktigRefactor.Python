class Priced:
    def amount(self):
        return ["priced"]


class Taxed(Priced):
    def amount(self):
        return ["taxed"] + super().amount()


class Shipped(Priced):
    def amount(self):
        return ["shipped"] + super().amount()


class Order(Taxed, Shipped):
    def amount(self):
        return ["order"] + super().amount()


assert Order().amount() == ["order", "taxed", "shipped", "priced"]
