seen = []


class Recording(type):
    def __new__(metaclass, name, bases, namespace):
        seen.append("__annotate_func__" in namespace or "__annotations__" in namespace)
        return super().__new__(metaclass, name, bases, namespace)


class Settings(metaclass=Recording):
    if 0:  # |if
        limit: int
    else:
        pass


assert seen == [True]
