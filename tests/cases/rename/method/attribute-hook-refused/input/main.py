class Order:
    def __getattr__(self, name):
        return lambda: name

    def total(self):  # |total
        return 3


assert Order().total() == 3
assert Order().other() == "other"
