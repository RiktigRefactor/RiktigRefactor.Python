import inspect

secret = 41  # |secret


def peek():
    return inspect.getargvalues(inspect.stack()[-1].frame).locals["secret"]


assert peek() == 41
