class Answering(type):
    @classmethod
    def __prepare__(cls, name, bases):
        return {"scaled": lambda value, factor: value - factor}


def scaled(value, factor):  # |factor
    return value * factor


class Prices(metaclass=Answering):
    price = scaled(5, 2)


assert Prices.price == 3
assert scaled(5, 2) == 10
