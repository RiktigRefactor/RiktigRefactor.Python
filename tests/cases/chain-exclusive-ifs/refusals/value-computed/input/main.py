def steps(items):
    count = len(items)
    trace = []
    if count == 0:  # |if
        trace.append("empty")
    if count == 1:
        trace.append("one")
    return trace


assert steps([]) == ["empty"]
assert steps([1]) == ["one"]
