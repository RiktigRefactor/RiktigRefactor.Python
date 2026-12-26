def count(size, log):
    log.append(size)  # [size]
    log.append(size)
    size += 1
    return log


assert count(1, []) == [1, 1]
