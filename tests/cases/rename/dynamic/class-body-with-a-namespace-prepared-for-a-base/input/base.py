class Names(dict):
    def __missing__(self, key):
        if key.isupper():
            return len(key)
        raise KeyError(key)


class Meta(type):
    @classmethod
    def __prepare__(metacls, name, bases):
        return Names()


class Base(metaclass=Meta):
    pass
