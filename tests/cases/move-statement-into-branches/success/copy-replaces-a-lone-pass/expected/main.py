def f(x, log):
    if x is None:
        log.append(x)
    elif x == 1:
        pass  # Nothing yet.
        log.append(x)
    elif x == 2:
        log.append("two")
        pass
        log.append(x)
    else:
        log.append(x)
    return log


assert [f(x, []) for x in (None, 1, 2, 3)] == [[None], [1], ["two", 2], [3]]
