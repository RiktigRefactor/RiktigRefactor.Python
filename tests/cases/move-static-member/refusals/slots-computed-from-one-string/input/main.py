class Target:
    J = 2
    __slots__ = "LIM b".split()


class Source:
    K = 1
    LIM = 5  # |LIM


assert Source.LIM == 5
