import types

import scaling


class Answering(type):
    @classmethod
    def __prepare__(cls, name, bases):
        other = types.SimpleNamespace(scaled=lambda value, factor: value - factor)
        return {"scaling": other}


class Prices(metaclass=Answering):
    price = scaling.scaled(5, 2)


assert Prices.price == 3
assert scaling.scaled(5, 2) == 10
