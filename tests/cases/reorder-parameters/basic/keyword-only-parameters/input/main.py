trace = []


def noted(value):
    trace.append(value)
    return value


def pad(text, *, fill=" ", width):  # |pad
    return text.rjust(width, fill)


assert pad("x", width=3) == "  x"
assert pad("x", fill=noted("-"), width=noted(3)) == "--x"
assert trace == ["-", 3]
