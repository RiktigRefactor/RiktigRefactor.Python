class Rounded(Exception):
    def __str__(self):  # |__str__
        try:
            return override
        except NameError:
            return "2"


assert str(Rounded()) == "2"
