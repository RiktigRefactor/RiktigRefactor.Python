def make_double():
    Money = float

    def double(price):
        doubled: Money = price * 2  # |doubled
        return doubled

    return double


double = make_double()
assert double(2) == 4
assert double.__code__.co_freevars == ("Money",)
