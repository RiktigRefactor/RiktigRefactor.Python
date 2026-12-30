from fancy_prices import Fancy


class Rounded(Fancy):  # |Rounded
    def total(self):
        return 2

    def __repr__(self):
        return "Rounded"



def check_marked_methods_override(cls):
    for name, member in vars(cls).items():
        if getattr(member, "__dict__", None):
            assert any(name in vars(base) for base in cls.__mro__[1:]), name

check_marked_methods_override(Rounded)
