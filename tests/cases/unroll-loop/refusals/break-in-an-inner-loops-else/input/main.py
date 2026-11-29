def stop_early():
    trace = []
    for outer in range(3):  # |for
        trace.append(outer)
        for inner in ():
            pass
        else:
            break
    return trace


assert stop_early() == [0]
