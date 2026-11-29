calls = []


def ordered():
    value = calls.append("value")  # |value
    calls.append("between")
    return value


assert ordered() is None
assert calls == ["value", "between"]
