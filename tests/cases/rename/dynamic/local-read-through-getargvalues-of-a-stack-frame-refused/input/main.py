import inspect


def peek():
    return inspect.getargvalues(inspect.stack()[1].frame).locals["secret"]


def f():
    secret = 41  # |secret
    return peek() + secret


assert f() == 82
