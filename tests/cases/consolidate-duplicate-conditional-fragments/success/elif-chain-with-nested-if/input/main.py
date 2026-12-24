def describe(n):
    parts = []
    if n < 0:  # |if
        parts.append("negative")
        parts.append("number")
    elif n == 0:
        parts.append("zero")
        parts.append("number")
    else:
        if n % 2:
            parts.append("odd")
        else:
            parts.append("even")
        parts.append("number")
    return " ".join(parts)


assert describe(-1) == "negative number"
assert describe(0) == "zero number"
assert describe(3) == "odd number"
assert describe(4) == "even number"
