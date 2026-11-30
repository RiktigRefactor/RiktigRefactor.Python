def sign(n):
    if n < 0:  # |if
        return "-"
    elif n > 0:
        return "+"
    else:
        return "0"


assert [sign(n) for n in (-1, 0, 1)] == ["-", "0", "+"]
