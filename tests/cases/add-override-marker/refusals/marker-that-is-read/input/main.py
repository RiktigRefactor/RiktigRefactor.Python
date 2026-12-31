class Rounded(Exception):
    def __str__(self):  # |__str__
        return "2"


marked = [name for name, method in vars(Rounded).items() if getattr(method, "__override__", False)]
assert marked == []
