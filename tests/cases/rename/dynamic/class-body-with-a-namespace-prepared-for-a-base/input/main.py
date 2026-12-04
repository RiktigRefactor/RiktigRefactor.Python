from base import Base


def double(function):  # |double
    return lambda self: function(self) * 2


class Color(Base):
    @double
    def get(self):
        return 5


assert Color().get() == 10
print(Color().get())
