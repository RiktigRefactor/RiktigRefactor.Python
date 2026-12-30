from _override import override


class Names(dict):
    def __missing__(self, name):
        if name.startswith("__") or name in ("Price", "property"):
            raise KeyError(name)
        return len


class Meta(type):
    @classmethod
    def __prepare__(cls, name, bases):
        return Names()

    def __new__(cls, name, bases, namespace):
        return super().__new__(cls, name, bases, dict(namespace))


class MetaOfPrices(Meta):
    pass


class Price(metaclass=MetaOfPrices):
    def total(self):
        return 1


class Rounded(Price):
    def total(self):  # |total
        return 2


assert Rounded().total() == 2
