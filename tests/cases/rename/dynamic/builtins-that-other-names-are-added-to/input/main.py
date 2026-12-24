import builtins

setattr(builtins, "trace", print)


def helper():  # |helper
    return 1


def call():
    return helper()


assert call() == 1
