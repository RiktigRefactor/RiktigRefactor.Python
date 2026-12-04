class Names(dict):
    def __missing__(self, key):
        if key.isupper():
            return len(key)
        raise KeyError(key)


class Meta(type):
    @classmethod
    def __prepare__(metacls, name, bases):
        return Names()


scale = 10  # |scale


class Color(metaclass=Meta):
    factor = scale * 2


assert Color.factor == 20
print(Color.factor)
