def lines():
    found: list[Later] = []
    found.append("a")
    return found


class Later:
    pass


assert lines() == ["a"]
