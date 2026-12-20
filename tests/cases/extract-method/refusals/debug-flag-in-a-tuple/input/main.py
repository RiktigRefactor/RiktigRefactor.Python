def flags():
    return (__debug__, 1)  # [__debug__]


assert flags() is flags()
