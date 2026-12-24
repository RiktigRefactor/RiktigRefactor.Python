def pick(flag):
    choice = 1
    if flag:
        choice = 2
    trace = []
    if choice == 1:  # |if
        trace.append("one")  # the first

    # the second
    if choice == 2:
        trace.append("two")
    return trace


assert pick(False) == ["one"]
assert pick(True) == ["two"]
