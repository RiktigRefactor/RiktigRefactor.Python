"""Nothing here changes __builtins__."""


def double(x):
    return x * 2 + 1  # [x * 2]


# Not even __builtins__.
assert double(2) == 5
