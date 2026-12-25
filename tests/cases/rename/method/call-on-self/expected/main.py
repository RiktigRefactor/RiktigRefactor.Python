class Order:
    def amount(self):
        return 3

    def label(self):
        return self.amount() + 1


# total stays in this comment and string
assert Order().label() == 4, "total and more"
