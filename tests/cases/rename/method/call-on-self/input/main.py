class Order:
    def total(self):
        return 3

    def label(self):
        return self.total() + 1  # |total


# total stays in this comment and string
assert Order().label() == 4, "total and more"
