class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return t"{self.total()}"


assert Order().label().interpolations[0].expression == "self.total()"
