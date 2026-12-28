def lines():
    found = []  # |found
    found.append("a")
    return found


class Later:
    pass


assert lines() == ["a"]
