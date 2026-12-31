class Price:
    def total(self):  # noqa: D102
        return 1


class Rounded(Price):  # |Rounded
    def totl(self):
        return 2



def check_marked_methods_override(cls):
    for name, member in vars(cls).items():
        if getattr(member, "__dict__", None):
            assert any(name in vars(base) for base in cls.__mro__[1:]), name

check_marked_methods_override(Rounded)
