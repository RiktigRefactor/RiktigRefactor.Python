def make():
    # [
    def step():
        return 1

    return step
    # ]


assert make().__qualname__ == "make.<locals>.step"
assert make()() == 1
