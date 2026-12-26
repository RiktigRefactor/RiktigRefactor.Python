class Priced:
    def total(self):  # |total
        return ["priced"]


class Taxed(Priced):
    def total(self):
        return ["taxed"] + super().total()


class Shipped(Priced):
    def total(self):
        return ["shipped"] + super().total()


class Order(Taxed, Shipped):
    def total(self):
        return ["order"] + super().total()


assert Order().total() == ["order", "taxed", "shipped", "priced"]
