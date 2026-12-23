def make():
    # [
    class Point:
        pass

    def step():
        return Point

    return step
    # ]


step = make()
print(step.__qualname__, step().__qualname__)
assert (step.__name__, step().__name__) == ("step", "Point")
