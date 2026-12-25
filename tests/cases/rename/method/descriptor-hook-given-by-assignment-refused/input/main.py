owners = []


class Field:
    pass


Field.__set_name__ = lambda self, owner, name: owners.append(owner)


class Order:
    field = Field()

    def total(self):  # |total
        return 3

    def label(self):
        return self.total()


Kind = owners[0]

class Special(Kind):
    def total(self):
        return 5


assert Special().label() == 5
