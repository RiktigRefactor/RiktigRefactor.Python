def tag(text, marker, *more):  # |marker
    return marker + text + "".join(more)


assert tag("a", "*") == "*a"
