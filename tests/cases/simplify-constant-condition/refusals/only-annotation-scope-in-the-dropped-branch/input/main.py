seen = []


class Recording(type):
    def __new__(metaclass, name, bases, namespace):
        seen.append("__classdictcell__" in namespace)
        return super().__new__(metaclass, name, bases, namespace)


class Point(metaclass=Recording):
    if 0:  # |if
        def move(self) -> "Point":
            return self


assert seen == [True]
