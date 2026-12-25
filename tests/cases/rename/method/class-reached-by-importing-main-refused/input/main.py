class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


import __main__

Kind = __main__.Order

class Special(Kind):
    def total(self):
        return 5


assert Special().label() == 5
