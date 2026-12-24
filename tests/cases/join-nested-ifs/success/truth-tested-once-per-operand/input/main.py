tests = []


class Flag:
    def __init__(self, name, value):
        self.name = name
        self.value = value

    def __bool__(self):
        tests.append(self.name)
        return self.value


def run(a, b):
    tests.clear()
    if Flag("a", a):  # |if
        if Flag("b", b):
            tests.append("body")
    return tests[:]


assert run(False, True) == ["a"]
assert run(False, False) == ["a"]
assert run(True, False) == ["a", "b"]
assert run(True, True) == ["a", "b", "body"]
