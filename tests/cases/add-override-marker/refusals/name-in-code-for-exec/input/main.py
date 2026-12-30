class Rounded(Exception):
    def __str__(self):  # |__str__
        return "2"


assert str(Rounded()) == "2"
try:
    exec("print(override)")
except NameError:
    pass
else:
    raise AssertionError("the name is there")
