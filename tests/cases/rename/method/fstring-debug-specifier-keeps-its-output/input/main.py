class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return f"{self.total()=}"


assert Order().label() == "self.total()=3"
