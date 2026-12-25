def f(x, log):
    if x is None:
        pass
    elif x == 1:
        pass  # Nothing yet.
    elif x == 2:
        log.append("two")
        pass
    else:
        pass
    log.append(x)  # |log
    return log


assert [f(x, []) for x in (None, 1, 2, 3)] == [[None], [1], ["two", 2], [3]]
