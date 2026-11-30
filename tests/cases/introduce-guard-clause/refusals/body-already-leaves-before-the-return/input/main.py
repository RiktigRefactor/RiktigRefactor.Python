def sign(n):
    if n < 0:  # |if
        return "-"
    return "+"


assert [sign(-1), sign(1)] == ["-", "+"]
