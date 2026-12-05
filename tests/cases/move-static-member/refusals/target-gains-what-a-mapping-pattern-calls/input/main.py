from collections.abc import Mapping


class T:
    def __len__(self):
        return 1


class S:
    @staticmethod
    def get(key, default=None):  # |get
        return 7

    def describe(self):
        return "S"


Mapping.register(T)
try:
    match T():
        case {"size": size}:
            raise AssertionError("T has no method get")
except AttributeError:
    pass
