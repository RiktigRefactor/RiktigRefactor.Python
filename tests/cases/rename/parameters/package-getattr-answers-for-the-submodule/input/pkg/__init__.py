class NS:
    @staticmethod
    def f(x):
        return -x


def __getattr__(name):
    if name == "lib":
        return NS
    raise AttributeError(name)
