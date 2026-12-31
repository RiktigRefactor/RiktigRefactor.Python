class Source:
    K = 1

    @staticmethod
    def f():  # |f
        import collections

        return collections.namedtuple("P", "a b")


P = Source.f()
