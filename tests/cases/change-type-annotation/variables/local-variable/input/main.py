def lines():
    found: list = []  # |found
    found.append("a")
    return found


class Later:
    pass


assert lines() == ["a"]
