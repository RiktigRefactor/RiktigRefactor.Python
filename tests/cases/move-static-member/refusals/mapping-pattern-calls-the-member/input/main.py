from collections.abc import Mapping


class T:
    def describe(self):
        return "T"


class Settings:
    def __len__(self):
        return 1

    @staticmethod
    def get(key, default=None):  # |get
        return 7


Mapping.register(Settings)
match Settings():
    case {"size": size}:
        pass
assert size == 7
