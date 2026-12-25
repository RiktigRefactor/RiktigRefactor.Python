class Order:
    def amount(self):
        return 3

    def label(self):
        return f"self.total()={self.amount()!r}"


assert Order().label() == "self.total()=3"
