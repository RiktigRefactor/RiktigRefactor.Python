import inspect


class Commands:
    def run(self, count):  # |count
        return count


def described(commands):
    for name in dir(commands):
        if not name.startswith("_"):
            yield str(inspect.signature(getattr(commands, name)))


assert list(described(Commands())) == ["(count)"]
assert Commands().run(1) == 1
