import builtins

setattr(builtins, "trace", print)


def fresh():
    return 1


def call():
    return fresh()


assert call() == 1
