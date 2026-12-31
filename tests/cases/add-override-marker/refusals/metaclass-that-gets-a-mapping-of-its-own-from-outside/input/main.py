from typing import override


class Meta(type):
    pass


Meta.__prepare__ = classmethod(lambda *arguments, **options: {"override": lambda method: None})


class Price(metaclass=Meta):
    def total(self):
        return 1


class Rounded(Price):
    def total(self):  # |total
        return 2


assert Rounded().total() == 2
