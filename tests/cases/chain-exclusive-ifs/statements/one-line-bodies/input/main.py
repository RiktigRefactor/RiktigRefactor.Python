def pick(flag):
    choice = "a"
    if flag: choice = "b"
    trace = []
    if choice == "a": trace.append("a")  # |if
    if choice == "b": trace.append("b"); trace.append("again")
    return trace


assert pick(False) == ["a"]
assert pick(True) == ["b", "again"]
