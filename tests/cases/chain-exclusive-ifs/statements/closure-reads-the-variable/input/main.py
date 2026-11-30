def pick(flag):
    choice = 1
    if flag:
        choice = 2
    read = lambda: choice
    trace = []
    if choice == 1:  # |if
        trace.append(read())
    if choice == 2:
        trace.append(read())
    return trace


assert pick(False) == [1]
assert pick(True) == [2]
