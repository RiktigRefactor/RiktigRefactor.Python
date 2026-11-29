def add():
    total = [1]

    def replace():
        nonlocal total
        total = [10]
        return [2]

    value = replace()  # |value
    total += value
    return total


assert add() == [10, 2]
