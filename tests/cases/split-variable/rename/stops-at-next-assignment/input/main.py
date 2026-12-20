def steps():
    trace = []
    value = 1
    trace.append(value)
    value = 10  # |value
    trace.append(value)
    value = value + 5
    trace.append(value)
    return trace


assert steps() == [1, 10, 15]
