def extracted():
    return __debug__

def flags():
    return (extracted(), 1)


assert flags() == (__debug__, 1)
