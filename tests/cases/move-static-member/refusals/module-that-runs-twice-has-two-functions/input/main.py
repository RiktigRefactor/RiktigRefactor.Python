class Source:
    K = 1

    @staticmethod
    def f():  # |f
        return 1


def count():
    Source.f.calls = getattr(Source.f, "calls", 0) + 1
    return Source.f.calls


if __name__ == "__main__":
    import user

    count()
    assert (user.go(), count()) == (1, 2)
