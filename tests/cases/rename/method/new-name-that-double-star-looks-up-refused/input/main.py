class Order:
    def total(self):  # |total
        return ["a"]

    def __getitem__(self, name):
        return 1


try:
    dict(**Order())
except TypeError:
    pass
else:
    raise AssertionError
