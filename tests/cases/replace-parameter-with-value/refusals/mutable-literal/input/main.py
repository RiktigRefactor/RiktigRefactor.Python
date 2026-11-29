def collect(item, into):  # |into
    into.append(item)
    return into


assert collect(1, []) == [1]
assert collect(2, []) == [2]
