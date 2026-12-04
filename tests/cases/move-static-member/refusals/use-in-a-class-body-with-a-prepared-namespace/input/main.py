import abc


class Names(dict):
    def __missing__(self, key):
        if key == "Target":
            return Decoy()
        raise KeyError(key)


class Meta(abc.ABCMeta):
    @classmethod
    def __prepare__(metacls, name, bases):
        return Names()


class Decoy:
    def __getattr__(self, name):
        return 0


class Target:
    kind = "target"


class Source:
    other = 1
    limit = 5  # |limit


class Configuration(metaclass=Meta):
    largest = Source.limit * 2


assert Configuration.largest == 10
print(Configuration.largest)
