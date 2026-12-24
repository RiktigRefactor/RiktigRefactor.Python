def call():
    def names(a, b):  # |names
        return list(vars())

    return names(1, 2)


assert call() == ["a", "b"]
