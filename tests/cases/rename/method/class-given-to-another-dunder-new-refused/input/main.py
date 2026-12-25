class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()

    @classmethod
    def register(cls):
        Keeper.__new__(cls)


kept = []


class Keeper:
    def __new__(cls):
        kept.append(cls)


Order.register()
Kind = kept[0]

class Special(Kind):
    def total(self):
        return 5


assert Special().label() == 5
