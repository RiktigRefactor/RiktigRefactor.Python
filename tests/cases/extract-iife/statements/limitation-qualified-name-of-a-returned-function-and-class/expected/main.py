def make():
    def _extracted1():
        class Point:
            pass

        def step():
            return Point

        return step
    return _extracted1()


step = make()
print(step.__qualname__, step().__qualname__)
assert (step.__name__, step().__name__) == ("step", "Point")
