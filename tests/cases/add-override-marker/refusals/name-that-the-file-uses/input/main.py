override = 3


class Rounded(Exception):
    def __str__(self):  # |__str__
        return str(override)


assert str(Rounded()) == "3"
