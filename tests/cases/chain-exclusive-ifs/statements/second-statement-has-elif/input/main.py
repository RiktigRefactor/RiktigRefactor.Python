def pick(flag):
    choice = 1
    if flag:
        choice = 3
    trace = []
    if choice == 1:  # |if
        trace.append("one")
    if choice == 2:
        trace.append("two")
    elif choice == 3:
        trace.append("three")
    return trace


assert pick(False) == ["one"]
assert pick(True) == ["three"]
