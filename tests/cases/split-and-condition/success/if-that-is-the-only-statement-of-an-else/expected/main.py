def name(n):
    if n == 0:
        return "zero"
    else:
        if n > 0:
            if n % 2:
                return "odd"
    return "other"


assert [name(n) for n in (0, 1, 2, -1)] == ["zero", "odd", "other", "other"]
