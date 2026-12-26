import builtins

tests = []


class Flag:
    def __bool__(self):
        tests.append("bool")
        return False


__builtins__ = {**vars(builtins), "bool": lambda value: value}


def choose(first, second):
    if bool(first) and second:  # [bool(first) and second]
        return "both"
    return "not both"


assert choose(Flag(), 1) == "not both"
assert tests == ["bool"]
