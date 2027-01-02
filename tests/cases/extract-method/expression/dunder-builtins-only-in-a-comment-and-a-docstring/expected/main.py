"""Nothing here changes __builtins__."""


def doubled(x):
    return x * 2

def double(x):
    return doubled(x) + 1


# Not even __builtins__.
assert double(2) == 5
