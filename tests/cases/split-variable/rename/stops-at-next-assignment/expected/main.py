def steps():
    trace = []
    value = 1
    trace.append(value)
    tens = 10
    trace.append(tens)
    value = tens + 5
    trace.append(value)
    return trace


assert steps() == [1, 10, 15]
