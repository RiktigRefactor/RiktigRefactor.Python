import enum

size = 3  # |size


class A(enum.IntEnum):
    x = size


assert int(A.x) == 3
