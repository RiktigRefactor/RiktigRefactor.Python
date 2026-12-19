def two_actions():
    first = lambda: 1  # [lambda: 1]
    second = lambda: 1
    first.label = "first"
    return hasattr(second, "label")


assert not two_actions()
