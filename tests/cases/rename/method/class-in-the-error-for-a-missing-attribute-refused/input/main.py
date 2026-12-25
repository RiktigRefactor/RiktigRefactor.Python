class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


try:
    Order.missing
except AttributeError as error:
    Kind = error.obj

class Special(Kind):
    def total(self):
        return 5


assert Special().label() == 5
