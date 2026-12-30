class Price:
    def total(self):
        return 1

    def __class_getitem__(cls, item):
        return item


class Free:
    pass


class Rounded(Price[Free]):
    def total(self):  # |total
        return 2



def check_marked_methods_override(cls):
    for name, member in vars(cls).items():
        if getattr(member, "__dict__", None):
            assert any(name in vars(base) for base in cls.__mro__[1:]), name

check_marked_methods_override(Rounded)
