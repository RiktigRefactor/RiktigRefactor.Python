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


def base():
    return Meta("Price", (), {})


class Rounded(base()):
    def __str__(self):  # |__str__
        return "2"


assert str(Rounded()) == "2"
