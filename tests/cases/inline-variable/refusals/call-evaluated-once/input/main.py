calls = []


def twice():
    value = calls.append(1)  # |value
    return value, value


assert twice() == (None, None)
assert calls == [1]
