import builtins

builtins.__dict__.update({"helper": lambda: 2})


def call():
    return helper()


assert call() == 2


def helper():  # |helper
    return 1


assert call() == 1
