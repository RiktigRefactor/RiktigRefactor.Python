def signature(function):
    return function("b", "-")


def tag(text, marker):  # |marker
    return marker + text


assert tag("a", "*") == "*a"
assert signature(tag) == "-b"
