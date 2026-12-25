import abc


class Order:
    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


kept = []


class Sellable(abc.ABC):
    @classmethod
    def __subclasshook__(cls, kind):
        kept.append(kind)
        return False


assert not isinstance(Order(), Sellable)
Kind = kept[0]

class Special(Kind):
    def total(self):
        return 5


assert Special().label() == 5
