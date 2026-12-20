seen = []


class Recording(type):
    def __new__(metaclass, name, bases, namespace):
        seen.append("__classcell__" in namespace)
        return super().__new__(metaclass, name, bases, namespace)


class Child(metaclass=Recording):
    def name(self):
        if 0:  # |if
            return super().name()
        return "child"


assert seen == [True]
assert Child().name() == "child"
