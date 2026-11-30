def pick(flag):
    choice = 1
    if flag:
        choice = 2
    trace = []
    if choice == 1:
        trace.append("one")  # the first

    # the second
    elif choice == 2:
        trace.append("two")
    return trace


assert pick(False) == ["one"]
assert pick(True) == ["two"]
