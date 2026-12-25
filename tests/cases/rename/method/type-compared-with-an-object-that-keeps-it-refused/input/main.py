class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


kept = []


class Keeper:
    def __eq__(self, other):
        kept.append(other)
        return False


assert type(Order()) != Keeper()
Kind = kept[0]

class Special(Kind):
    def total(self):
        return 5


assert Special().label() == 5
