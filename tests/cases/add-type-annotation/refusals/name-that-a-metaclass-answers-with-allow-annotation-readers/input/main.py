class Answering(dict):
    def __missing__(self, name):
        if name == "int":
            raise RuntimeError("int is not for this class")
        raise KeyError(name)


class Meta(type):
    @classmethod
    def __prepare__(cls, name, bases):
        return Answering()


class Order(metaclass=Meta):
    def total(self, price):  # |price
        return price


assert Order().total(1) == 1
